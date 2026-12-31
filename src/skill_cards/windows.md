Windows and PowerShell
- Paths can hold spaces, brackets and accents, and ignore case: use -LiteralPath, quote, and pass arguments as a list. A .cmd or .bat goes through cmd.exe, which reads & % ^ again.
- By default a failed native program does not stop a script, even with ErrorActionPreference Stop: test $LASTEXITCODE just after it.
- Windows PowerShell 5.1 has no && or ?: , writes UTF-16 with > and the ANSI code page with Set-Content, and ConvertTo-Json stops at depth 2. State the encoding on both sides.
- An open file can usually not be replaced or deleted. Close it first, and write a new file beside the old one before the replacement.
- A junction is not a symbolic link: a check of links must see both before a recursive deletion.
- Stopping a process leaves its children alive: stop the whole tree, also on a timeout.
