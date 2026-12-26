"""Talk to the shop in your terminal. No keys and no number needed.

  python3 -m app.cli          type lines, Ctrl C to stop
  python3 -m app.cli --demo   play a fixed sample call
"""
import sys

from .shop import GREETING, Session, Shop

DEMO = [
    "anna rendu kg arisi venum",
    "aama confirm",
    "paal irukka",
    "en kadan evlo, murugan",
    "bhaiya do packet doodh chahiye",
    "haan confirm",
    "mera udhaar bakaya kitna hai",
    "priya",
    "nandri",
]


def main():
    shop, session = Shop(), Session()
    print("Shop:", GREETING["tanglish"])
    if "--demo" in sys.argv:
        for line in DEMO:
            print("Caller:", line)
            print("Shop:", shop.reply(session, line))
        return
    while True:
        try:
            line = input("Caller: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        print("Shop:", shop.reply(session, line))


if __name__ == "__main__":
    main()
