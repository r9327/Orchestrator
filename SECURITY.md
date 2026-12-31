# Security policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.5.x | Yes |
| 0.4.x and older | No |

## Reporting a vulnerability

Report it privately through GitHub's
[private vulnerability reporting](https://github.com/r9327/Orchestrator/security/advisories/new),
or to the address in the repository owner's profile. If neither is available, open an
issue that only asks for a private contact, without any detail.

Please include:

- what the problem is, and which file or command is involved,
- how to reproduce it,
- the impact you expect.

You should get an acknowledgement within a few days. If the report is valid,
a fix and a release follow; if it is not, you will be told why.

## What counts as a vulnerability

The security surface of this project is:

- **the command line, and the policy and configuration files it reads**
- **what an agent can change: scope, protected files, approval and publication**
- **what an agent receives: no key that can pay, no file that Git ignores**

There is no network listener and no dependency outside the Python standard library.

A bug that makes the project misbehave in a way a user can trigger is a bug,
and is welcome as an issue. A bug that lets someone who should not have
access reach data they should not see is a vulnerability, and should be
reported privately.

## What is not a vulnerability

- A missing hardening that has no exploit path.
- A finding that depends on an already-compromised machine.
- A denial of service against your own instance.
