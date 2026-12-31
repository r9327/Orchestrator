Failures that stay hidden
- For each handler, name the other errors that it also catches. It keeps the expected ones and lets the rest go up.
- A default, an empty list or an old value given after a failure must be visible to the caller. Otherwise it looks like a success.
- Check the result of what does not raise: exit code, partial write, count of changed rows, rejected promise, task that nobody awaits.
- Look at the state after a failure in the middle: what is saved, what is retried, what is done twice. A retry has a limit and repeats only what can be repeated.
- Cleaning up must run, and must not replace the first error. A cancellation is not swallowed as an ordinary error.
- A test makes each new failure happen and checks what the caller gets.
- A fallback that the request or the documentation asks for is not a defect.
