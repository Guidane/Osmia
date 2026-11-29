# Osmia

Tracks **item definitions**: what is bought from another company, physical (counted in stock: small electronics, hardware, zip ties, tape…) or not (services, subscriptions, licences, statements of work), **records** of what is really there (what arrived
of an order, stock; an **asset** is one kept one by one with an asset tag: a tool, lab equipment, a device or harness
built), orders, budgets, devices with their
connectors and pins, the harnesses between them, and setups grouped by project, each drawn as its devices and
harnesses. Each item definition, asset, device, harness and setup has a documentation page and a picture; item definitions and assets print
on label sheets.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python serve.py
```

Open http://127.0.0.1:8000. The first time, Osmia asks for the administrator account. Everything Osmia keeps is in
`data\` (or `OSMIA_DATA_DIR`): the database and uploaded files. For real use set `OSMIA_DEBUG=0`,
`OSMIA_SECRET_KEY` and `OSMIA_ALLOWED_HOSTS`, and run `serve.py --host 0.0.0.0`. Password reset mails need
`OSMIA_EMAIL_HOST`, `OSMIA_EMAIL_USER`, `OSMIA_EMAIL_PASSWORD`, `OSMIA_EMAIL_FROM` (without them they're printed on
the console). Administrators add users, and can change anything in bulk, at `/admin/`.

**Demo data**: to try Osmia, an administrator switches the demo data on (their name, top right → Demo data, or
`.\.venv\Scripts\python manage.py demo`). It goes in next to your own data and every row it made is remembered, so
switching it off (`manage.py demo --off`) takes exactly those away again; a demo item your real data uses by then (a real
order of a demo item definition) is kept, and said. See `web/demo.py`.

**Archive**: nothing is deleted for good by accident. 🗄 Archive (on every thing's page, and in place of every delete)
takes something out with all that belongs to it (a harness's wires, a device's connectors, their files and pages)
and keeps it in *their name → Archive*, to restore as it was, the links to it from elsewhere too. Something another
needs (an item definition on an order, a setup with harnesses) is refused, saying what needs it. Only there, and
only an administrator, deletes an archived one for good (its files from the disk too). See `web/archive.py`.

**Moving the data** to another Osmia (or keeping a backup): an administrator exports everything to one .zip file — the
database and every uploaded file — on *their name → Export / import*, or with `manage.py export_data [file.zip]`.
Importing it elsewhere (same page, or `manage.py import_data file.zip`) replaces *all* the data there, users too; what
was there is first saved to `dataackups\`. An export from an older Osmia is brought up to date by the migrations; one
from a newer Osmia is refused until that one is updated. See `web/backup.py`.

**Bringing records in** (from an older Osmia, a spreadsheet, screenshots, datasheets): *their name → Import* takes an
Osmia data file (JSON: vendors, locations, categories, departments, item definitions, projects, setups, budgets,
devices, harnesses, stock, assets, orders, any of them), a device or harness file, or item definitions or budgets as
Excel or CSV; all of a file or, when anything in it is wrong, nothing. [AI-INSTRUCTIONS.md](AI-INSTRUCTIONS.md) tells
an AI how to make those files (give it the file with the screenshots or whatever you have); the Import page's ⬇ AI
instructions is the same with the names this Osmia has (its families, categories, item definitions, ...) added.
`manage.py ai_instructions` writes AI-INSTRUCTIONS.md again from `web/ai.py`. See `web/datafile.py`.

**Updating Osmia**: an administrator downloads the code from GitHub (*Code → Download ZIP*) and uploads it on *their
name → Update Osmia*. Osmia checks it is its code and not older than the data, saves the data and the code it has now
in `dataackups\`, puts the new code in place, installs the requirements if they changed, runs the migrations and starts
again by itself (when run with `serve.py`, which watches over the server; otherwise start it again yourself). If any of
that fails, the old code and the data are put back. See `web/update.py`; the version is in `osmia/version.py`.

**Migrations**: each part's database changes are in its `migrations/` folder, in git; they run on every start of
`serve.py` and with each update, so new code brings its database changes with it.

## The parts

| Part | What it is |
|---|---|
| `inventory/` | **Item definitions** (a kind: physical, or a service, subscription, licence or statement of work, which are ordered and received but never kept in stock nor used in a harness or device; number, description, category, manufacturer, vendor and their number, last price, minimum stock), **vendors**, **locations** (a tree: building → room → shelf → bin), how many of each item definition are in each location, and every movement of stock (added, moved, used, counted, received). Stock changes only through `inventory/stock.py`, and never goes below zero. A connector **family** is the one place its face is defined: in its **connector editor** (`inventory/faces.py`) it starts from a single row, two rows, a D-sub, a circle or a grid, and its contacts are then dragged into place, renumbered, added or taken away, in an outline (box, D-sub, round) fitted around them, or one of its own (its corners dragged, new ones pulled out of the middle of an edge); its pin and socket **genders** are made with it, and the socket side is drawn mirrored. A harness's page then draws its pinout, each connector's face on the far sides with its pins in place, the wires between columns of contact numbers, and picking a wire set lights up its contacts and pins. **Families** group item definitions that can take each other's place (the same D-sub 9 plug from other makers), sit in a tree of **branches** (D-sub, Circular / M12: a device connector picks its family in a popup with that tree on the left), split into **genders** (pin, socket, …): a harness end, wire or item, or a device connector, can name the family ("D-sub 9") or a gender of it ("D-sub 9 / socket") instead of one item definition; their stock counts together, building takes the most stocked first, and ordering what is missing orders the part of it last ordered. **Categories**: item definitions and assets each have their own tree. They hold **attributes** for what is in them, trickling down to the categories under them: text, whole numbers, numbers, a choice from a list, yes/no, an **auto number** (an ID: prefix and digits, given on saving, one count through its tree), **interacts with** item definitions of a category (named by you, e.g. "Mates with sockets"; the other side shows it under its own name, e.g. "Mates with pins") or a **link** to any item definition or an asset (e.g. "Crimped with"). Lists show and filter by them. See `inventory/attributes.py`. |
| `records/` | **Records**: what is really there. Receiving an order line makes one (so does stock added by hand, a harness or device built): so many of an item definition, in a location, from that order; the records of an item definition are its stock, each delivery its own (using stock takes from the oldest first, moving part of one splits it; `inventory/stock.py`). What is bought but is no thing (a subscription) is a record without a location. An item definition marked **Is asset** (on its form) is kept one by one: each piece its own record with an **asset tag** (given when it arrives: the order offers the next free ones), and then a serial number, asset number, who looks after it, checked out and brought back, in use, away for calibration or repair, moved, retired; calibration every so many months (Home lists those due within two weeks); its history. Each harness or device built is such a record too (a harness with a checklist of its wires, placed then verified). **Assets** (`/assets/`) lists the records with an asset tag, by the categories of their item definitions; **asset fields** (`/assets/fields/`) are what every asset fills in (a cost centre, an inventory number). The old `assets/` folder only keeps its migrations. |
| `orders/` | **Orders** to vendors, of item definitions: a draft with its lines, placed (with when it is expected), received line by line (each a record: stock in a location, an asset with its tag, a subscription; whoever made it hears what arrived), or cancelled. **Reorder** on an item definition puts it on the vendor's draft order. **＋ Add item** at the top of a draft opens a list of the item definitions (search it, or pick a category) and of the assets waiting to be ordered; it opens again after each one added. Or **ask someone to order**: describe what you need (with the budget, vendor and who should order it if you know); who is asked (else the administrators) hears of it, adds the lines and places it, and you hear when it is ordered: the Requests tab and Home show the open ones. Home lists what is still to come (late first) and the item definitions below their minimum. See `orders/service.py`. |
| `budgets/` | **Budgets**: a tree (FY2026 › Engineering › Test equipment), each with an amount, an owner, maybe a department, a setup and a period. Orders are charged to a budget: planned while a draft, spent once placed (what arrived and what is still to come); **other costs** (services, travel) are added on the budget. What is spent rolls up through the budgets above; the owner hears when one is overspent, and an order's page says before placing it when it would overspend. Amounts show with `OSMIA_CURRENCY` (e.g. €) if set. See `budgets/money.py`. |
| `devices/` | **Devices**: designs, made in-house or bought (a power supply), with their **connectors** (designator, item definition) and each connector's **pins** (number, signal), edited as a table; saved as **versions** (seen, and restored: connectors kept by designator, so what plugs into them stays). Each one built or bought is an asset. |
| `harnesses/` | **Harnesses**, each in a setup: their **connectors** (an item definition or family each; which device connector each plugs into is the setup's to say), **pinout** (from a connector's pin to another's: signal, set, set type, colour, gauge, length, wire item definition) and other items, edited as tables or in the drawing, each setting where it shows: a wire's gauge and purpose (PWR, GND, TX+, … from a tree) as tags by its connector, its set over its twist; **loopbacks** (back into the same connector, nested so no wires cross, in a set too, shielded or twisted, a purpose each way: TX out, RX back); what is wrong (the same two pins joined twice); the **parts list**; versions. Building one makes an asset with a checklist of its wires, and can take its item definitions out of stock. |
| `work/` | **Projects** (at `/projects/`): what the work is for, with a status and an owner; a setup or an order is of one project, a device or an asset (a tool too) can be in several; a project can be part of another (**sub-projects**, as deep as need be), the list showing them as a tree; each project's page lists its sub-projects and what is in it and in them (marked with the sub-project), its notes, files and documentation. |
| `setups/` | **Setups** (at `/setups/`): each one a set of devices and the harnesses between them (`setups/contents.py`), grouped by the project they are in (and its sub-projects; there is no tree of setups). **Copy** makes a new setup in the same project with everything this one has; the harnesses are the same ones, and a setup can place any harness of its project's setups. The setup's page draws it (drag the devices), lists each placed harness's connectors plugged into a device connector of its own choosing (picked from the list; a harness added finds the one free connector of its family by itself), what is wrong (a harness not plugged in, not into a connector of that device, two in one connector, a wire on a pin the device connector hasn't, a signal not the pin's), and **what it needs** to be built (devices, harnesses, item definitions against stock; order what is missing). In the diagram each device is a box with its name; its connectors are squares on its outline, labelled, that slide along it (they start on the side facing what they are plugged into); each harness line has a handle that pins it where it is put (grey: free, blue: pinned). Someone can **ask for a harness** between two devices of a setup (what is needed, who should make it): it shows as a dashed line in the diagram and on Home; drawing a harness between the two closes it, and who asked hears. |
| `projects/` | Only the migrations of setups from before 5.18, when their app was called projects; `setups/migrations/0001` moved their tables over. No code. |
| `web/` | The site itself: the first run, **Home** (reports each person picks for themselves: Edit, a ✕ on each, ＋ Add report), notifications; the **lists with a tree** (`web/browse.py`, `web/briefs.py`, `browser.js`: a tree on the left, what the one picked holds in a table in the middle, the details of the row picked on the right: item definitions, assets, harnesses, connector families, devices, orders, vendors, setups, projects, locations, budgets, users); the Notes card changed in place; **documentation** (`web/pages.py`, at `/docs/`): pages like a wiki, general or of something (a project, item definition, device, …), under each other, written in an editor with a toolbar (headings, text styles, lists, links, tables, pictures; kept as cleaned HTML, `web/markup.py`), every save kept (history, bring an old version back), found by what they say; **files** of anything (`web/files.py`): a Files card on each page, files picked or dropped on it, pictures as thumbnails, one picture the **preview** (on its page and in lists); what they can belong to is `web/things.py`; **labels** (`web/labels.py`: one or many item definitions or assets on an A4 sheet of labels, in several sizes, showing what is chosen, kept as the default for item definitions or assets); versions (`web/versions.py`), editing rows as a table (`web/rows.py`), Excel export (`web/excel.py`), what every page shares (`web/shortcuts.py`), the shared styles, the `demo` command. |
| `accounts/` | Logging in, profile, passwords; **departments** (a tree, with a manager, its people, budgets and setups; everyone sees them) and, for administrators, the **users** page: making people, changing them, making them administrators or stopping their log-in, putting them in a department. |

**CSV**: the ⬇ CSV buttons on the item definitions, a location, the orders, the assets, the budgets, a budget, the users, the
devices, a device, a harness and what a setup needs download what the page shows as a .csv file (UTF-8, opens in
Excel); a page of several tables (a harness: pinout, groups, connectors, parts list) as a .zip of one .csv each. The
item definitions' and budgets' ⬆ Import take that file back, edited (an Excel file too).

**Labels**: tick item definitions or assets in their list and press 🏷 Labels (none ticked: all those listed), or 🏷 Label on one.

The ☰ menu at the top left leads to the apps (item definitions, orders, locations, setups, devices, assets); what belongs to one is reached from inside it (categories and vendors from the item definitions, budgets and vendors from the orders, harnesses from the setups). Administrators find the users under their name, top right.

## Developing

```powershell
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py runserver
.\.venv\Scripts\python manage.py test                 # every processor (--parallel 1: one at a time)
.\.venv\Scripts\python manage.py test --slowest 20    # one at a time, then the 20 slowest tests and set-ups
```

Tests make their users with a quick password hash (see `osmia/settings.py`) and run spread over every processor
(`osmia/testrunner.py`). Browser tests (`--tag browser`) use `web/tests/browser.py` and need Playwright
(`pip install -r requirements-dev.txt`) and Edge, Chrome or `playwright install chromium`.
