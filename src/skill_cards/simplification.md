Restructuring without a change of behavior
- Before an edit, list who uses each moved or removed name: callers, tests, configuration, command lines, texts that build the name. No use found by a search is a doubt, not a proof, for a public name.
- Outputs, errors, order and side effects stay the same. Tests of the public behavior pass unmodified. If one must change, the behavior changed.
- An indirection stays if its removal would spread its content over its callers. It goes if nothing is left of it. Two similar pieces that change for different reasons are not duplicates.
- One owner for each rule and each state. Dependencies go one way.
- Remove what the change makes useless: old path, option, parameter, import, test helper, documentation. No compatibility layer without a known user.
- Report what you saw outside the request. Do not touch it.
