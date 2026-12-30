Qt and PySide
- Only the GUI thread touches widgets, models shown by a view, and QPixmap. A worker sends plain data by a signal. Long work, a sleep or processEvents in a slot blocks or reenters the window.
- Keep a Python reference to each thread, worker, animation and window without a parent, or it can vanish while it runs. An object moved to a thread has no parent.
- On close: ask the worker to stop, and let its thread finish before the objects go away. A wait() in the GUI thread blocks for ever if the worker waits for that thread. A late result must not reach a closed window.
- Connect a signal once: a connection made at each refresh runs the slot several times. Block the signals of a widget that the code itself fills.
- A model announces each change: beginInsertRows and endInsertRows, dataChanged. Many rows go through a view and a model, not one widget each.
- An exception in a slot does not reach the caller. PySide prints it and goes on, PyQt can end the program: a test must check the effect. Tests run with QT_QPA_PLATFORM=offscreen.
- Sizes come from layouts, not from pixels, for the zoom of the screen and long texts. Keep the tab order, the focus and the names for a screen reader.
