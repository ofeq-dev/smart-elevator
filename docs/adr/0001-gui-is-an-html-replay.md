# The GUI is a self-contained HTML replay

The brief requires a GUI but leaves its design open. We generate one self-contained HTML page per
run that replays finished simulations, with several **Allocation methods** racing side by side on the
same **Requests**. A desktop window (tkinter) was the obvious alternative. We rejected it because
tkinter is missing from many Python installs, including the development machine. The HTML page
needs nothing beyond a browser and keeps the project standard-library only.
