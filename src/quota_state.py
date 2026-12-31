"""Account-scoped observations in the existing shared usage database."""
import contextlib
import hashlib
import os
import time

from . import settings, store


_STATUSES = ("unknown", "allowed", "allowed_warning", "rejected")
_MAX_EPOCH = 253402300799


def storage_scope(agent):
    """Share one provider profile across repos without storing its path."""
    resolved, default = (os.path.normcase(settings.profile_folder(agent, env)) for env in (None, {}))
    if resolved == default:
        return agent
    return agent + ":" + hashlib.sha256(os.fsencode(resolved)).hexdigest()


@contextlib.contextmanager
def transaction():
    """One atomic change of the evidence. Technical refusals stay apart from the quota windows."""
    with store.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS quota_account(
            agent TEXT PRIMARY KEY, account TEXT NOT NULL DEFAULT '',
            identity_seen REAL NOT NULL DEFAULT -1, identity_since REAL NOT NULL DEFAULT -1,
            claimed REAL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS quota_windows(
            agent TEXT NOT NULL, account TEXT NOT NULL, quota_group TEXT NOT NULL,
            window TEXT NOT NULL, model TEXT NOT NULL,
            minutes INTEGER, status TEXT NOT NULL, used REAL, reset REAL,
            observed REAL NOT NULL, source TEXT NOT NULL,
            PRIMARY KEY(agent, account, quota_group, window))""")
        db.execute("""CREATE TABLE IF NOT EXISTS provider_health(
            agent TEXT, reason TEXT, observed REAL, PRIMARY KEY(agent, reason))""")
        yield db


def _number(value, maximum):
    if type(value) in (float, int) and 0 <= value <= maximum:
        return value


def _normalized(observation) -> dict | None:
    group, window = observation.get("group"), observation.get("window")
    model, source = observation.get("model"), observation.get("source")
    seen = _number(observation.get("observed"), _MAX_EPOCH)
    status = observation.get("status", "unknown")
    if not all(isinstance(value, str) and value for value in (group, window, source)):
        return None
    if seen is None or status not in _STATUSES or (model is not None and not isinstance(model, str)):
        return None
    return dict(group=group, window=window, model=model or "", status=status, observed=seen, source=source,
                minutes=_number(observation.get("minutes"), _MAX_EPOCH) or None,
                used=_number(observation.get("used"), 100), reset=_number(observation.get("reset"), _MAX_EPOCH))


def _account(db, agent, account, started):
    current, seen, since = db.execute(
        "SELECT account, identity_seen, identity_since FROM quota_account WHERE agent=?",
        (agent,)).fetchone() or ("", -1, -1)
    if started < since or (account and account != current and started <= seen):
        return None
    if not account or started <= seen:
        return current
    if not current:
        # A first identity cannot tell which account produced an earlier anonymous rejection.
        db.execute("""UPDATE quota_windows SET account=?
            WHERE agent=? AND account='' AND status='rejected'""", (account, agent))
    db.execute("""INSERT INTO quota_account(agent, account, identity_seen, identity_since)
        VALUES(?,?,?,?) ON CONFLICT(agent) DO UPDATE SET
        account=excluded.account, identity_seen=excluded.identity_seen,
        identity_since=excluded.identity_since""",
        (agent, account, started, since if current == account else started))
    return account


def save(agent, observations, account=None, snapshot_started=None, verified_groups=()):
    """Apply one observation batch. Use its start time to reject races with account changes."""
    rows = [row for observation in observations if (row := _normalized(observation)) is not None]
    if not rows and not account:
        return
    scope = storage_scope(agent)
    started = time.time() if snapshot_started is None else snapshot_started
    with transaction() as db:
        current = _account(db, scope, account, started)
        if current is None:
            return
        if current and not account and any(row["source"] == "codex_account_read" for row in rows):
            # A read missing identity may belong to a different account. It can stop
            # a call, but it cannot grant permission or replace known-account metrics.
            rows = [row for row in rows if row["status"] == "rejected"]
            verified_groups = ()
        # Partial reads, older observations and less restrictive signals at the same instant
        # cannot lift a known rejection. Apply every window independently.
        db.executemany("""INSERT INTO quota_windows VALUES(
            :agent,:account,:group,:window,:model,:minutes,:status,:used,:reset,:observed,:source)
            ON CONFLICT(agent, account, quota_group, window) DO UPDATE SET
                model=COALESCE(NULLIF(excluded.model, ''), quota_windows.model),
                minutes=excluded.minutes, status=excluded.status, used=excluded.used,
                reset=excluded.reset, observed=excluded.observed, source=excluded.source
            WHERE (excluded.status != 'unknown' OR quota_windows.status = 'unknown'
                OR (quota_windows.status = 'allowed' AND excluded.used IS NOT NULL)
                OR (quota_windows.status = 'allowed_warning' AND excluded.used >= 100))
              AND (excluded.observed > quota_windows.observed
                OR (excluded.observed = quota_windows.observed AND (
                    excluded.status = 'rejected'
                    OR (excluded.status = 'allowed_warning' AND quota_windows.status != 'rejected')
                    OR (excluded.used >= 100 AND quota_windows.status != 'rejected')
                    OR quota_windows.status = 'unknown')))
              AND (quota_windows.status != 'rejected' OR excluded.status = 'rejected'
                OR quota_windows.reset IS NULL OR excluded.reset IS NULL
                OR excluded.reset >= quota_windows.reset)
              AND (quota_windows.status != 'rejected' OR excluded.status = 'rejected'
                OR quota_windows.window NOT IN ('unscoped','restriction')
                OR excluded.source = 'codex_account_read')""",
            (dict(row, agent=scope, account=current) for row in rows))
        if any(row["status"] in ("allowed", "allowed_warning") and row["observed"] >= started for row in rows):
            for group in verified_groups:
                db.execute("""DELETE FROM quota_windows
                    WHERE agent=? AND account=? AND quota_group=? AND window='unscoped'
                      AND status='rejected' AND reset <= ? AND observed < ?""",
                    (scope, current, group, started, started))


def read(agent=None):
    """Return only the windows for each provider's currently observed account."""
    providers = {storage_scope(name): name for name in (settings.FOLDERS if agent is None else (agent,))}
    placeholders = ",".join("?" for _ in providers)
    rows = store.select("quota_windows", f"""SELECT w.agent, w.quota_group, w.window,
        NULLIF(w.model, ''), w.minutes, w.status, w.used, w.reset, w.observed, w.source
        FROM quota_windows AS w LEFT JOIN quota_account AS a ON a.agent=w.agent
        WHERE w.account=COALESCE(a.account, '') AND w.agent IN ({placeholders})
        ORDER BY w.agent, w.quota_group, w.window, w.model""", tuple(providers))
    names = ("agent", "group", "window", "model", "minutes", "status", "used", "reset", "observed", "source")
    return [dict(zip(names, (providers[row[0]], *row[1:]))) for row in rows]


def forget(agent, rows):
    """Delete exactly these observations. A newer signal for the same window is kept."""
    if not rows:
        return False
    scope = storage_scope(agent)
    with transaction() as db:
        current = db.execute("SELECT account FROM quota_account WHERE agent=?", (scope,)).fetchone()
        return sum(db.execute("""DELETE FROM quota_windows WHERE agent=? AND account=?
                AND quota_group=? AND window=? AND status=? AND observed=?""",
                (scope, current[0] if current else "", row["group"], row["window"],
                 row["status"], row["observed"])).rowcount for row in rows) == len(rows)


def renew(agent, rows, limits, now):
    """Date these refusals again, only if all of them are unchanged. Of several programs, a single one succeeds."""
    scope, health = storage_scope(agent), health_scope(agent)
    with transaction() as db:
        current = db.execute("SELECT account FROM quota_account WHERE agent=?", (scope,)).fetchone()
        windows = [(scope, current[0] if current else "", row["group"], row["window"], row["observed"]) for row in rows]
        failures = [(health, reason, seen) for reason, seen in limits]
        where = "WHERE agent=? AND account=? AND quota_group=? AND window=? AND observed=?"
        same = "WHERE agent=? AND reason=? AND observed=?"
        if not all(db.execute("SELECT 1 FROM quota_windows " + where, key).fetchone() for key in windows) or not all(
                db.execute("SELECT 1 FROM provider_health " + same, key).fetchone() for key in failures):
            return False
        db.executemany("UPDATE quota_windows SET observed=? " + where, [(now, *key) for key in windows])
        db.executemany("UPDATE provider_health SET observed=? " + same, [(now, *key) for key in failures])
        return True


def forget_billing(agent):
    """Delete what a payment refusal left, of every account. The next Codex reading then takes place at once."""
    scope = storage_scope(agent)
    with transaction() as db:
        found = db.execute("DELETE FROM quota_windows WHERE agent=? AND window GLOB 'billing*' AND status='rejected'", (scope,)).rowcount
        # Before 0.5.0, a payment refusal was also saved as a refusal of the quota. A later attempt could date the payment again.
        found += db.execute("""DELETE FROM quota_windows WHERE agent=? AND window='unscoped' AND source='execution' AND observed <= (
            SELECT MAX(observed) FROM provider_health WHERE (agent=? OR agent GLOB ?) AND reason='billing')""", (scope, scope, scope + "@*")).rowcount
        found += db.execute("DELETE FROM provider_health WHERE (agent=? OR agent GLOB ?) AND reason IN ('billing','native_billing')",
                            (scope, scope + "@*")).rowcount
        if found:
            db.execute("UPDATE quota_account SET claimed=NULL WHERE agent=?", (scope,))


def claimed(agent):
    """Return the time of the last reserved refresh."""
    return next((row[0] for row in store.select("quota_account", "SELECT claimed FROM quota_account WHERE agent=?", (storage_scope(agent),))), None)


def unbind(agent):
    """Another account may be connected. Until a reading names it, no evidence of the last one speaks for it.

    A reading that started before may still describe the last one: it is then refused.
    """
    with transaction() as db:
        db.execute("""UPDATE quota_account SET claimed=NULL, account='', identity_seen=-1, identity_since=?
            WHERE agent=?""", (time.time(), storage_scope(agent)))


def account(agent):
    """The connected account, as a fingerprint. Empty when nothing named it."""
    return next((row[0] for row in store.select("quota_account", "SELECT account FROM quota_account WHERE agent=?", (storage_scope(agent),))), "")


def health_scope(agent):
    """Whose failures these are. The reading of Codex settles its own ones, before it can name the account."""
    name = account(agent) if agent == "claude" else ""
    return storage_scope(agent) + ("@" + name if name else "")


def health(agent):
    """Every technical refusal still recorded for this provider, as (reason, time)."""
    return store.select("provider_health", "SELECT reason, observed FROM provider_health WHERE agent=?", (health_scope(agent),))


def save_health(agent, reason, now, claim=None):
    """Record a technical refusal, or lift the older ones: ready lifts those of calls, native_ready those of readings.

    claim: only if this account reading is still the expected one.
    """
    scope = health_scope(agent)
    with transaction() as db:
        if claim is not None and not db.execute("SELECT 1 FROM quota_account WHERE agent=? AND claimed=?", (
                storage_scope(agent), claim)).fetchone():
            return
        if reason in ("ready", "native_ready"):
            db.execute("DELETE FROM provider_health WHERE agent=? AND observed<=? AND (reason GLOB 'native_*')=?",
                       (scope, now, reason == "native_ready"))
            return
        if reason.startswith("native_"):  # The reading ended, whatever its answer.
            db.execute("DELETE FROM provider_health WHERE agent=? AND reason='native_pending'", (scope,))
        db.execute("""INSERT INTO provider_health VALUES(?,?,?)
            ON CONFLICT(agent,reason) DO UPDATE SET observed=excluded.observed
            WHERE excluded.observed>provider_health.observed""", (scope, reason, now))


def identify(agent, name, started):
    """Name the connected account. The evidence of the others stays, and counts again when they return."""
    before, scope = account(agent), health_scope(agent)
    if name == before:
        return
    save(agent, [], name, started)
    if not before:  # The first name owns what was seen without one.
        with transaction() as db:
            db.execute("UPDATE OR REPLACE provider_health SET agent=? WHERE agent=?", (health_scope(agent), scope))


def claim(agent, now, interval):
    """Reserve one short refresh interval without holding a database lock during I/O."""
    scope, last = storage_scope(agent), claimed(agent)
    if last is not None and abs(now - last) < interval:
        return False
    with transaction() as db:
        # Competing refreshers can all read an expired claim. Only one can replace it.
        # A significant backward clock correction permits a single new claim at the corrected time.
        won = db.execute("""INSERT INTO quota_account(agent, claimed) VALUES(?,?)
            ON CONFLICT(agent) DO UPDATE SET claimed=excluded.claimed
            WHERE claimed IS NULL OR ABS(excluded.claimed - claimed) >= ?""", (scope, now, interval)).rowcount == 1
        if won:
            # Until the reading ends, nobody may take its absence for a permission.
            db.execute("INSERT OR REPLACE INTO provider_health VALUES(?,'native_pending',?)", (scope, now))
        return won
