# PoE2 Hub

A small page for Path of Exile 2 with four tabs:

- **Spectres**: every monster you can bind, with speed, damage, life, Spirit cost, weapon, skills and places.
- **Beasts**: every beast you can tame, including the bosses for Spirit Walker.
- **Patch notes**: with separate markers for spectres, beasts, companions and minions.
- **Links**: trade site, poe2db and more.

## Start it

You need Windows, the Steam version of Path of Exile 2 and [Python 3](https://www.python.org/downloads/) 3.10 or newer (no extra packages).
Double-click `start.bat`. For an icon on your desktop, make a shortcut to it and pick `hub.ico` as its icon.

The first start needs the internet: it gets the table layout and the Spectre Wiki lists.

## How it stays up to date

Every start does this in the background, in a few seconds:

1. Reads the monster data from your own game files. It only reads; it never changes the game.
2. Once a day, checks the Spectre Wiki and poe2db for extra names and places.
3. Gets the newest patch notes from poe2db.

The **Update** button at the top does all three right away, also the once-a-day check. For that button a small hidden helper keeps running
until you close the hub. Only your own PC can reach it.

The open page shows the new data by itself. If a new league changes how the game files are laid out, the hub gets the newest
[table layout](https://github.com/poe-tool-dev/dat-schema). If that one is not ready yet, the last good list stays, the page says why, and
the hub tries again at the next start. The same happens when the new numbers make no sense next to the old ones. Details are in `update/log.txt`.

To unpack the game data it needs a file named `oo2core_*_win64.dll`. It looks for one in your installed Steam games (For Honor has one) and in the
`update` folder. The file is not part of this project. Without it, the list that comes with the project is shown.

## What is not from the game files

- Spectre Spirit cost: the files do not hold the final number. It is worked out with the formula from
  [Path of Building pull request 3133](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2/pull/3133).
- Monsters that are placed by hand in a map, and some places: from poe2db, Path of Building and the Spectre Wiki, kept in `update/sites.json`.

## Test it

    python -B -X utf8 update/test_update.py

This needs the game. It pretends the game or a site changed and checks that good data arrives and bad data is refused.

## Credits

Data: [poe2db](https://poe2db.tw/us/), [Spectre Wiki](https://poe2spectrewiki.com/), [Path of Building](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2).
The table layout is downloaded from [dat-schema](https://github.com/poe-tool-dev/dat-schema). Licence texts: `THIRD_PARTY_LICENSES.txt`.
This is a fan project. It is not made or approved by Grinding Gear Games.
