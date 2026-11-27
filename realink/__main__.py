import sys

from .ui.app import App

background = "--background" in sys.argv
sys.exit(App(background=background).run([a for a in sys.argv if a != "--background"]))
