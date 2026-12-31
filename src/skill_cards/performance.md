Performance
- Measure the reported case before the edit, with a command that can run again and a size close to the real one. Without a measure, change nothing for speed.
- Find what dominates: repeated reading, queries or processes in a loop, work that grows with the square of the input, waiting. Correct that only.
- One query for a set replaces one query for each item. A list that can grow is read by pages, or with a limit that the caller sees.
- The result must be the same: compare old and new outputs, order, errors and edge cases included.
- A cache has a key that holds all that changes the answer, and a limit. If the answer can change without its key, it also needs a moment when it is refreshed.
- A long input is read as a stream when the request allows it.
- Give both measures in the summary. If the gain is within the noise, take the change out.
