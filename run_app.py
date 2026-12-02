"""Entry point used by the packaged app."""
import multiprocessing

from japanflights.main import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
