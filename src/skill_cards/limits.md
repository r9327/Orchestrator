Limits of the request
- For each limit in the request, check the value just before it, on it and just after it, then empty, zero, one, and a repeated value.
- Check the arguments before the first use of an input. A wrong argument gives its error even when the input is a stream, a missing file or never read. A request for nothing returns without reading.
- Choose with the exact value and round only what is shown, unless the request rounds earlier. Then check that rounding did not reach the next unit or limit.
- The caller keeps its objects: neither the arguments nor what they contain are changed or shared with the result, unless asked.
- Expected values in tests come from the request, not from the code or the same formula. One test for each promised error.
- If two readings are possible, take the literal one and name it in the summary. Add no limit of your own.
