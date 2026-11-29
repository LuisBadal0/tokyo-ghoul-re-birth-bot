"""Open the bot's window:  python app.py   (TokyoGhoulBot.exe is built from this)."""
import sys

from tgbot.app import main

if __name__ == "__main__":
    main(sys.argv[1:])
