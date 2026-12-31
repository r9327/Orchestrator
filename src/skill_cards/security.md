Security of this change
- For each value that someone else controls (request, file, archive, message, database text), follow it from its entry to where it acts: query, command, path, URL, template, deserializer. Say where it is checked. A check in a function that is only assumed to run is no check.
- A removed or moved check, and a new caller that goes around one, count as much as a new line.
- Commands take a list of arguments, queries take parameters. A value that starts with "-" can become an option.
- A path is resolved, links included, then compared with its root by components: "/app2" starts with "/app".
- Being logged in does not give a right on this object: apply the access rule of the project to this object on each access.
- When a check cannot run, the answer is no. Secrets stay out of logs, errors, URLs and command lines.
- A secret written in the code is a finding, even in a test or an example. A value put in a page is escaped for its place there. A request that changes something from a browser session proves that it comes from this site.
- Test the refusal: the forbidden input, with nothing written after it.
- A finding needs an attacker, the input they control, and the effect. Settings and constants of the operator are trusted.
