#!/usr/bin/env python3
"""RunCosts static site generator.

Usage:  python3 build.py            -> dist/          (production: clean URLs)
        python3 build.py --preview  -> dist-preview/  (.html links, preview banner)

Quarterly price-cap update: change CAP below, then re-run the build and upload dist/.
"""
import csv, hashlib, html, json, os, re, shutil, sys
from datetime import date

# ------------------------------------------------------------------ settings
SITE_NAME = "RunCosts"
SITE_URL  = "https://runcosts.co.uk"
CAP = {
    "rate": 26.32,
    "period": "1 Oct – 31 Dec 2026",
    "label": "Ofgem price cap average for 1 Oct – 31 Dec 2026 (standard variable tariff, Direct Debit, England, Scotland & Wales).",
    # Announced next cap; set to "" once it takes effect
    "next": "The standard tariff price cap rises to 32.69p/kWh on 1 January 2027.",
}
NEXT = CAP.get("next", "")
PREVIEW = "--preview" in sys.argv
# Ads, partner boxes and email sign-up only appear once they are real (or in preview builds).
SHOW_ADS = PREVIEW
SHOW_OFFERS = PREVIEW
SHOW_EMAIL = PREVIEW
EXT = ".html" if PREVIEW else ""
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "dist-preview" if PREVIEW else "dist")
DATA = os.path.join(HERE, "data", "appliances.csv")
TODAY = date.today().isoformat()
R = CAP["rate"]
# Cache-busting version for shared assets, so browsers pick up changes straight away
def _v(f): return hashlib.md5(open(os.path.join(HERE, "src", f), "rb").read()).hexdigest()[:8]
V_CSS, V_JS = _v("style.css"), _v("calc.js")

esc = html.escape
def link(slug):
    if slug == "": return "index.html" if PREVIEW else "/"
    return slug + EXT
def money(p): return (f"{p:.1f}" if p < 10 else f"{round(p)}") + "p" if p < 100 else f"£{p/100:.2f}"
def pounds(p): return f"£{round(p/100):,}" if p >= 10000 else f"£{p/100:.2f}"
def mins(m):
    m = float(m)
    if m < 60: return (f"{m:g}") + " minutes"
    h, r = int(m // 60), round(m % 60)
    return f"{h} hour{'s' if h != 1 else ''}" + (f" {r} minutes" if r else "")
def slugify(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")

# ------------------------------------------------------------------ wording
# Noun phrase used in questions; default is "a/an <name in lower case>".
PHRASE = {
 "ceramic-hob-per-ring": ("run", "a ceramic hob"), "induction-hob-per-zone": ("run", "an induction hob"),
 "tv-led-lcd": ("run", "a TV"), "oled-tv": ("run", "an OLED TV"),
 "christmas-lights-led": ("run", "Christmas lights"), "led-strip-lights": ("run", "LED strip lights"),
 "hair-straighteners": ("run", "hair straighteners"), "curling-tongs": ("run", "curling tongs"),
 "dehumidifier-compressor": ("run", "a dehumidifier"), "dehumidifier-desiccant": ("run", "a desiccant dehumidifier"),
 "cordless-vacuum-charging": ("charge", "a cordless vacuum"), "robot-vacuum-charging": ("charge", "a robot vacuum"),
 "electric-toothbrush-charging": ("charge", "an electric toothbrush"), "electric-shaver-charging": ("charge", "an electric shaver"),
 "electric-car-charging-home": ("charge", "an electric car at home"), "e-bike-charging": ("charge", "an e-bike"),
 "e-scooter-charging": ("charge", "an e-scooter"), "mobility-scooter-charging": ("charge", "a mobility scooter"),
 "electric-wheelchair-charging": ("charge", "an electric wheelchair"), "phone-charger": ("charge", "a phone"),
 "tablet-charger": ("charge", "a tablet"), "wi-fi-router": ("run", "a wi-fi router"),
 "electric-underfloor-heating": ("run", "electric underfloor heating"), "3d-printer": ("run", "a 3D printer"),
 "dvd-player": ("run", "a DVD player"), "led-bulb": ("run", "an LED bulb"),
}
UNIT = {"electric-blanket": "night", "heated-throw": "evening", "oil-filled-radiator": "day", "electric-fan-heater": "day",
        "convector-heater": "day", "electric-panel-heater": "day", "halogen-heater": "day", "infrared-heater": "day",
        "storage-heater": "night", "electric-towel-rail": "day", "electric-underfloor-heating": "day", "electric-fire": "evening",
        "dehumidifier-compressor": "day", "dehumidifier-desiccant": "day", "desk-fan": "day", "tower-fan": "day",
        "ceiling-fan": "day", "portable-air-conditioner": "day", "air-purifier": "day", "pond-pump": "day",
        "wi-fi-router": "day", "smart-speaker": "day", "fish-tank": "day", "baby-monitor": "night",
        "led-bulb": "day", "halogen-bulb": "day", "incandescent-bulb": "day", "christmas-lights-led": "day",
        "led-strip-lights": "day", "tv-led-lcd": "day", "oled-tv": "day", "desktop-computer": "day", "laptop": "day",
        "computer-monitor": "day", "air-fryer": "use", "cpap-machine": "night", "electric-toothbrush-charging": "day",
        "electric-wheelchair-charging": "charge", "mobility-scooter-charging": "charge", "e-bike-charging": "charge",
        "e-scooter-charging": "charge", "electric-car-charging-home": "charge", "cordless-vacuum-charging": "charge",
        "robot-vacuum-charging": "charge", "phone-charger": "charge", "tablet-charger": "charge",
        "electric-shaver-charging": "charge", "outdoor-security-light": "day", "immersion-heater": "day"}

INTRO = {
 "electric-pressure-cooker": 'Electric pressure cookers such as the Instant Pot cook under pressure, which cuts cooking times sharply, and their heater switches off once pressure is reached. A stew or curry usually costs much less than in an oven or on a hob.',
 "robot-vacuum-charging": "A robot vacuum's running cost is the electricity used to recharge it on its dock, which is very small. Even daily cleaning adds up to only a few pounds a year.",
 "steam-mop": 'Steam mops heat water to make steam, so they draw a fair amount of power, but sessions are short. A weekly clean of hard floors costs very little.',
 "carpet-cleaner": 'Carpet cleaners use a powerful motor, and some heat the water too, but they are used only occasionally. The cost per clean is small compared with hiring a machine or a professional.',
 "pressure-washer": 'Electric pressure washers draw a lot of power while the trigger is held, but jobs are usually short. A patio or car wash costs only pence in electricity; the water used may cost more.',
 "hedge-trimmer": 'Electric hedge trimmers have modest motors and are used only a few times a year. Their yearly running cost is usually negligible.',
 "leaf-blower": "Corded leaf blowers can be quite powerful, but they run only briefly in autumn. A season's use costs very little.",
 "pond-pump": 'A pond pump is low-powered but often runs all day, every day, so the cost builds up over a year. An efficient pump sized for your pond and fountain or filter keeps it down.',
 "curling-tongs": 'Curling tongs have low wattages and are used for short sessions, so each use costs a tiny fraction of a penny. Switching them off as soon as you finish keeps it that way.',
 "hot-air-styler": "Hot air stylers combine a hair dryer's heat and airflow with styling attachments, so they draw similar power to a hair dryer. Session length and heat setting make most of the difference.",
 "electric-toothbrush-charging": 'An electric toothbrush sits on its charger most of the day but draws only a watt or two. A year of charging costs very little.',
 "electric-shaver-charging": 'Charging an electric shaver uses very little electricity. Even daily shaving costs only pennies a year.',
 "computer-monitor": "A monitor's power use depends mainly on its size and brightness. Turning the brightness down and letting it sleep when idle are the easiest savings.",
 "tablet-charger": 'Charging a tablet costs only a little more than charging a phone, a fraction of a penny each time. The yearly cost is negligible.',
 "dvd-player": 'DVD and Blu-ray players use little power while playing and almost none on standby. Most of the electricity used while watching a film comes from the TV.',
 "projector": 'Projectors use more power than most TVs of a similar picture size, largely because of the lamp or laser light source. LED and laser models are generally more efficient than older lamp-based ones.',
 "inkjet-printer": 'Inkjet printers use very little electricity. The ink costs far more than the power, and many printers use some ink for cleaning when switched on, so leaving them on standby can be sensible.',
 "3d-printer": "A 3D printer's heated bed and nozzle use most of its power, and prints can run for many hours. Large or long prints cost more, but the filament usually costs more than the electricity.",
 "mobility-scooter-charging": "Charging a mobility scooter overnight usually costs well under a pound. If the scooter is essential to you, your energy supplier's Priority Services Register can give you extra support during power cuts.",
 "electric-wheelchair-charging": 'A powered wheelchair is usually charged overnight, and the charger draws most at the start before tapering off as the batteries fill. If you rely on it, ask your energy supplier about joining the Priority Services Register for extra help during power cuts.',
 "halogen-bulb": 'Halogen bulbs use several times more electricity than LEDs for the same light, and most have been phased out of sale in the UK. Swapping them for LEDs is one of the quickest savings in a home.',
 "incandescent-bulb": 'Old-style incandescent bulbs turn most of their electricity into heat rather than light. An LED giving the same brightness uses around 80–90% less.',
 "led-strip-lights": 'LED strip lights use very little power, even when left on for hours each evening. White and bright settings use more than dim colours.',
 "outdoor-security-light": 'Motion-sensor security lights are on for only a few minutes a night, so they cost very little. A light left on all night, especially an older halogen floodlight, costs far more.',
 "treadmill": "A treadmill's power use rises with speed and incline, and the motor works hardest on a steep, fast run. Even regular use usually costs much less than a gym membership.",
 "cpap-machine": 'CPAP machines run all night, every night, but draw modest power, and the heated humidifier uses the most. If you rely on one, ask your energy supplier about joining the Priority Services Register for extra help during power cuts.',
 "baby-bottle-steriliser": 'Electric steam sterilisers use a burst of power for a few minutes per cycle. Sterilising a full load at once is cheaper than several small runs.',
 "baby-bottle-warmer": 'A bottle warmer heats for only a few minutes, so each feed costs a tiny amount. Even several night feeds a day add up to very little.',
 "baby-monitor": 'Baby monitors draw only a few watts but often run all night. A year of use costs only a few pounds.',
 "sewing-machine": 'Sewing machines have small motors and a light, so they use very little electricity. Even long sewing sessions cost only pennies.',
 "electric-grill": 'An electric grill heats quickly and is used for short periods, so it costs less than heating a full oven for the same job. Grilling several items at once makes the most of the heat.',
 "rice-cooker": 'A rice cooker uses its full power only while the water boils, then switches to a low keep-warm setting. Switching it off once the rice is done avoids paying to keep it warm for hours.',
 "halogen-oven": 'Halogen ovens heat a small glass bowl with a bright lamp and a fan, so they warm up fast and suit small meals. Like an air fryer, they usually cost less per meal than a full-size oven.',
 "soup-maker": 'A soup maker heats and blends in one jug, typically in 20–30 minutes. That usually costs less than simmering soup on a hob and blending it separately.',
 "electric-pizza-oven": 'Electric pizza ovens reach very high temperatures, but they are small and cook each pizza in minutes. Most of the cost is in the preheat, so cooking several pizzas in one session is cheaper per pizza.',
 "food-dehydrator": 'Food dehydrators run at low power, but a batch can take 6–12 hours or more. Filling every tray in each batch gets the most out of the running time.',
 "sandwich-toaster": 'Sandwich toasters heat two plates for a few minutes, so each toastie costs very little. It is far cheaper than heating a grill or oven for one sandwich.',
 "food-processor": 'Food processors have powerful motors but run for seconds or minutes at a time, so they cost very little to use. Their yearly running cost is usually negligible.',
 "blender": "Even high-powered blenders run for only a minute or so per use, so each smoothie or soup costs a fraction of a penny. The motor's wattage matters much less than how long you run it.",
 "stand-mixer": 'Stand mixers draw a moderate amount of power for a few minutes at a time. Even regular bakers will spend very little a year running one.',
 "milk-frother": 'An electric milk frother heats a small amount of milk in a minute or two, so each drink costs a tiny amount. It uses less energy than heating milk in a pan.',
 "cooker-hood": "A cooker hood's cost depends on the fan speed and its lights. LED lights use very little; older halogen lights and the highest fan setting use the most.",
 "wine-cooler": 'Wine coolers run all year like a fridge, and thermoelectric models are often less efficient than compressor ones. A model with a good energy label and a spot away from heat sources keeps the cost down.',
 "steam-generator-iron": 'Steam generator irons heat a separate water tank as well as the soleplate, so they use more power than a standard iron. They iron faster, which can offset some of the extra cost for large piles.',
 "clothes-steamer": 'A handheld clothes steamer runs for only a few minutes per garment. It suits quick touch-ups and costs about the same per session as a short burst of ironing.',
 "electric-underfloor-heating": 'Electric underfloor heating is common in bathrooms and costs the same per kWh as any direct electric heater. A thermostat and timer stop it running when nobody is in the room.',
 "electric-patio-heater": 'Electric patio heaters use infrared heat to warm people outdoors, but much of the heat is lost to the open air. They cost a lot per hour, so they suit occasional evenings rather than regular use.',
 "ceiling-fan": 'Ceiling fans use very little power and move a lot of air, so they are a cheap way to keep cool. Many can run in reverse in winter to push warm air back down from the ceiling.',
 "bathroom-extractor-fan": 'Bathroom extractor fans are low-powered and run only for short periods. They cost very little to run and help prevent damp and mould.',
 "oled-tv": "OLED TVs light each pixel individually, so their power use changes with what is on screen: dark scenes use less, bright ones more. Overall, an OLED uses roughly the same as an LED TV of the same size, a little less for dark films and a little more for bright content such as sport, and far less than an old plasma set. Screen size and brightness settings make the biggest difference.",
 "smart-speaker": 'Smart speakers stay on all the time, listening for their wake word, but draw only a few watts. Even running all year, they cost very little.',
 "soundbar": 'Soundbars use modest power while playing and little on standby. Turning one fully off with the TV, rather than leaving it on standby, saves a small amount.',
 "streaming-box": 'Streaming sticks and boxes use very little power. Most of the electricity used while streaming comes from the TV, not the box.',
 "phone-charger": 'Charging a phone costs a fraction of a penny each time, so even daily charging adds up to very little over a year. Unplugging chargers saves only a tiny amount.',
 "e-scooter-charging": 'Charging an e-scooter battery costs only pennies. The cost per mile is far lower than any petrol vehicle.',
 "fridge": 'A fridge runs day and night, but its compressor only switches on when the temperature rises, so it uses far less than its wattage suggests. The yearly kWh figure on the energy label is the most reliable guide to its cost.',
 "american-fridge-freezer": 'American-style fridge freezers are large and often have ice and water dispensers, so they usually use more than a standard fridge freezer. Newer models with a good energy rating can cost noticeably less than older ones of the same size.',
 "chest-freezer": 'Chest freezers lose less cold air when opened, because cold air sinks and stays inside. That makes them one of the more efficient ways to store frozen food, especially when kept reasonably full.',
 "upright-freezer": 'Upright freezers are easier to organise than chest freezers, but cold air spills out each time the door opens. Frost-free models avoid manual defrosting but tend to use a little more energy.',
 "mini-fridge": 'Mini fridges are small, but they are often less efficient per litre than a full-size fridge, and some budget models are noisy and power-hungry. Check the energy label rather than assuming small means cheap.',
 "ceramic-hob-per-ring": 'Ceramic hobs heat a glass surface, which then heats the pan, so they take longer to warm up and cool down than induction. Matching the pan to the ring size and using lids cuts the cost.',
 "bean-to-cup-coffee-machine": "A bean-to-cup machine grinds the beans and heats the water for each drink, drawing a lot of power for a minute or two. Many also keep their boiler warm between drinks and run a rinse cycle when switched on and off, which adds to the cost, so an eco or auto-off setting helps.",
 "pod-coffee-machine": 'Pod machines heat a small amount of water quickly, so each cup costs very little in electricity. The pods themselves usually cost far more than the power to brew them.',
 "bread-maker": 'A bread maker runs for several hours, but the heating element is only on for part of the programme. A loaf usually costs less in electricity than baking one in a full-size oven.',
 "heated-clothes-airer": 'Heated airers use far less power than a tumble dryer, but they take much longer to dry clothes. Using a cover and placing the airer in a warm room speeds things up and cuts the hours it needs to run.',
 "iron": 'An iron draws a lot of power while heating up, then cycles on and off to hold the temperature. Ironing in one session rather than a few items at a time saves repeated warm-ups.',
 "tower-fan": 'Tower fans use very little power compared with air conditioning, because they move air rather than cooling it. They are one of the cheapest ways to stay comfortable in hot weather.',
 "desk-fan": 'A desk fan costs only pennies to run for a whole day. It cools you rather than the room, so it is most effective pointed straight at you.',
 "air-purifier": 'Air purifiers are low-powered, but many are left running all day and night. The highest fan speed uses several times more than the lowest, so auto or sleep modes make a real difference.',
 "vacuum-cleaner": 'Corded vacuum cleaners have high wattages but are used for only a short time, so the yearly cost is modest. Newer models are often limited to lower power ratings while still cleaning well.',
 "cordless-vacuum-charging": "A cordless vacuum's running cost is the electricity to recharge its battery, which is very small. The battery's lifespan and replacement cost matter far more than the charging.",
 "electric-lawn-mower": 'Corded and battery mowers cost very little to run compared with petrol mowers. A season of regular mowing usually costs only a few pounds in electricity.',
 "hair-straighteners": 'Hair straighteners have low wattages, so even daily use costs very little. Most of the energy goes into heating up, so switching them off as soon as you finish keeps the cost down.',
 "laptop": 'Laptops are designed to run on batteries, so they use far less power than a desktop computer. Even used all day, they cost very little to run.',
 "desktop-computer": "A desktop computer's power use depends on what it is doing: browsing and office work use much less than video editing or gaming. Sleep mode after a short idle period saves the most.",
 "wi-fi-router": 'A router uses little power, but it runs all day, every day. Most people leave it on for convenience; switching it off overnight saves only a small amount.',
 "led-bulb": 'LED bulbs use around 80–90% less electricity than old-style bulbs for the same brightness. They also last many years, so replacing the most-used lights first gives the quickest return.',
 "christmas-lights-led": 'Modern LED Christmas lights use very little power, even when left on for hours each evening through December. Older non-LED sets use several times more.',
 "e-bike-charging": 'Charging an e-bike battery costs very little, usually just pennies per charge. It is one of the cheapest forms of powered transport per mile.',
 "fish-tank": "Most of a fish tank's running cost comes from the heater in tropical tanks, plus the filter running all the time. Insulating the tank and keeping it away from draughts and windows reduces how hard the heater works.",
 "electric-fan-heater": 'Fan heaters warm a room quickly and cost little to buy, but they draw a lot of power while running. They suit short bursts in a small room, not heating a space for hours.',
 "convector-heater": 'Convector heaters warm the air, which rises and circulates round the room. They are cheap to buy, but every kWh of heat costs a full kWh of electricity, so long sessions add up.',
 "electric-panel-heater": 'Wall-mounted panel heaters are slim and usually have a thermostat and timer. Like all direct electric heaters, they turn each kWh of electricity into a kWh of heat, so the running cost depends mostly on how long they are on.',
 "halogen-heater": 'Halogen heaters give instant radiant heat to whoever is in front of them, rather than warming the whole room. That makes them useful for one person sitting still, but poor for heating a space.',
 "infrared-heater": 'Infrared panels heat people and surfaces directly, so a room can feel warm at a lower air temperature. They tend to have lower wattages than convector heaters, but still cost the same per kWh.',
 "storage-heater": 'Storage heaters charge up overnight and release heat through the day. They are designed for an off-peak tariff such as Economy 7, so enter your night rate for a realistic cost; at the standard rate they look far more expensive than they are.',
 "electric-fire": 'Most of the running cost of an electric fire comes from its heater, not the flame effect. With the heat switched off, the flame effect alone uses very little.',
 "heated-throw": 'A heated throw warms you directly rather than the room, so it uses a small fraction of the power of a space heater. It is one of the cheapest ways to stay warm on the sofa.',
 "electric-towel-rail": 'Electric towel rails are low-powered, but many are left on for hours a day. A timer is usually the biggest single saving.',
 "immersion-heater": 'An immersion heater is an electric element inside a hot water cylinder. A 3kW element running for an hour a day adds up quickly, so the timer setting and cylinder insulation matter most.',
 "electric-shower": 'Electric showers are among the most powerful appliances in a home, typically 8.5–10.5kW, but they only run for a few minutes. Shower length makes the biggest difference to the cost.',
 "hot-tub": "Most of a hot tub's cost comes from keeping the water hot between uses, not from the time you spend in it. A good insulated cover and the outside temperature make a big difference, so costs are much higher in winter.",
 "dehumidifier-desiccant": 'Desiccant dehumidifiers use more power than compressor models, but they work better in cold rooms and give off warmth while running. That extra heat can offset some of the cost in an unheated room.',
 "heat-pump-tumble-dryer": 'Heat pump tumble dryers recycle warm air instead of venting it, so they use roughly half the energy of a vented or condenser dryer. Cycles take longer, but each one costs much less.',
 "washer-dryer": "A washer dryer's cost is mostly in the drying part of the cycle. Drying a full load in one go uses more energy per kilo than a separate tumble dryer, and many models can only dry about half the wash load.",
 "microwave": 'Microwaves heat food directly and run for only a few minutes, so they are usually the cheapest way to cook or reheat small portions. The wattage on the front is the cooking power; the power drawn from the socket is higher.',
 "slow-cooker": 'Slow cookers use little power but run for many hours. Even so, a full slow-cooked meal usually costs less than running an electric oven for an hour.',
 "toaster": 'A toaster draws a lot of power for a couple of minutes, so each round costs very little. Toasting several slices at once is cheaper than heating a grill.',
 "induction-hob-per-zone": 'Induction hobs heat the pan directly using a magnetic field, so less energy is lost to the air than with a ceramic hob. They also respond quickly, so you spend less time waiting for heat.',
 "tv-led-lcd": 'Modern LED TVs use far less power than older plasma or CRT sets. Screen size and brightness are the biggest factors, and standby use is now very low on most models.',
 "games-console": 'Current consoles draw much more power while gaming than when streaming video or browsing menus. Rest or instant-on modes keep a small draw running when the console looks switched off.',
 "gaming-pc": "A gaming PC's power use depends heavily on the graphics card and how demanding the game is. Under load, a high-end machine can draw several times what it uses for browsing.",
 "electric-car-charging-home": 'Charging at home is usually the cheapest way to run an electric car, especially on an EV tariff with a cheap overnight rate. Enter your night rate for a realistic cost; the standard rate overstates it for most EV owners.',
 "hair-dryer": 'Hair dryers draw a lot of power but are used for only a few minutes. Drying time, and whether you use the hottest setting, make most of the difference.',
 "portable-air-conditioner": 'Portable air conditioners use far more power than fans, because they actively cool the air and vent heat outside. In the UK they are usually needed only for a few hot weeks a year.',
 "air-fryer": "Air fryers are small and heat up fast, so they usually cost much less per meal than a full-size electric oven.",
 "electric-oven": "A conventional electric oven heats a large box of air, which makes it one of the more expensive ways to cook a small meal.",
 "kettle": "A kettle draws a lot of power, but only for a few minutes. The cost depends on how much water you boil, not on the wattage.",
 "electric-blanket": "Electric blankets are one of the cheapest ways to stay warm in bed, because they heat you rather than the room.",
 "oil-filled-radiator": "Oil-filled radiators hold heat well, but every kWh of heat costs a kWh of electricity. That makes them expensive compared with gas central heating or a heat pump.",
 "dehumidifier-compressor": "Compressor dehumidifiers are fairly cheap to run. Desiccant models use more power but also give off some useful heat.",
 "tumble-dryer": "Tumble dryers are among the most expensive appliances in the home to run. Heat pump models use roughly half the energy of vented or condenser dryers.",
 "washing-machine": "Most of the energy goes into heating water, so wash temperature matters far more than the machine itself.",
 "dishwasher": "A full dishwasher on eco mode usually uses less energy and water than washing the same load by hand with hot water.",
 "fridge-freezer": "Fridge freezers run all year, so even a modest one adds up. The yearly kWh figure is printed on the energy label.",
}
TIPS = {
 "air-fryer": ["Don't preheat longer than the recipe needs, because most models are hot in 2–3 minutes.", "Cook in batches back to back while it's already hot.", "Larger baskets aren't less efficient as long as you fill them."],
 "electric-oven": ["Cook several things at once when the oven is on.", "Fan ovens can usually run about 20°C lower than conventional settings.", "Keep the door shut, because each opening loses a lot of heat."],
 "kettle": ["Boil only the water you need, because a full kettle takes roughly three times as long as one mug's worth.", "Descale regularly; limescale slows heating.", "Faster (higher-watt) kettles don't cost more per boil. The energy needed to heat the water is the same."],
 "electric-blanket": ["Pre-warm the bed, then switch to low or off.", "Use a timer or auto-off model.", "Check the blanket each season for wear, and replace it if wires show or it's over 10 years old."],
 "oil-filled-radiator": ["Use the thermostat rather than the highest setting.", "Heat one room with the door closed.", "For long-term heating, compare against a heat pump, which gives around three times more heat per kWh."],
 "dehumidifier-compressor": ["Set a target humidity (around 50%) rather than running it flat out.", "Run it in a closed room for best results.", "Placing it near drying laundry is often cheaper than a tumble dryer."],
 "tumble-dryer": ["Spin clothes at the highest speed your washing machine allows first.", "Don't overfill or underfill the drum.", "Clean the lint filter every cycle."],
 "washing-machine": ["Wash at 30°C, which uses much less energy than 40°C; modern detergents work fine.", "Eco cycles run longer but use less energy.", "Run full loads."],
 "dishwasher": ["Use the eco programme.", "Only run it full.", "Skip pre-rinsing under the hot tap."],
 "fridge-freezer": ["Find the kWh/annum figure on the energy label and set the slider to match.", "Keep the fridge at 3–5°C and the freezer at −18°C.", "Leave space behind for air to circulate, and defrost the freezer if ice builds up."],
}
CAT_TIPS = {
 "Kitchen": ["Use the smallest appliance that does the job: a microwave or air fryer usually beats the oven for small portions.", "Turn things off at the wall if they sit on standby all day.", "Check the energy label when you replace an appliance; running costs over its life often outweigh the price difference."],
 "Laundry": ["Wash at 30°C and run full loads.", "Spin at the highest speed the fabric allows before drying.", "Dry outside or on an airer when you can; heat is the expensive part."],
 "Heating": ["Heat the room you're in, with the door shut, rather than the whole house.", "Use the thermostat and a timer rather than the highest setting.", "Heating yourself (a blanket or heated throw) costs far less than heating the air."],
 "Cooling & air": ["Run it on the lowest setting that does the job.", "Close curtains on the sunny side during the day.", "Use a timer so it isn't left running in an empty room."],
 "Cleaning & garden": ["Corded tools only draw power while running, so costs are small; it's runtime that adds up.", "Charge cordless tools when needed, not continuously.", "Keep filters and blades clean so motors work less hard."],
 "Personal care": ["Most of these cost pennies; the bigger users are anything that heats, like hair dryers.", "Unplug chargers once devices are full.", "Use a lower heat setting where it does the job."],
 "Entertainment & tech": ["Switch off at the wall rather than leaving devices on standby.", "Turn down screen brightness; it's often the biggest single draw on a TV.", "Use power-saving or eco modes on consoles and computers."],
 "Transport": ["Charge on an off-peak or EV tariff if you have one; it can cut the cost by more than half.", "Avoid leaving batteries on charge long after they're full.", "Enter your actual off-peak rate using the rate button to see your real cost."],
 "Lighting": ["Swap halogen and old-style bulbs for LEDs, which use around 80–90% less.", "Use timers or smart plugs for decorative lighting.", "Turn lights off in empty rooms."],
 "Other": ["Check the power rating on the plug or label for the most accurate figure.", "A plug-in energy monitor shows exactly what a device uses.", "Turn things off at the wall when not in use."],
}
OFFPEAK = {"storage-heater", "electric-car-charging-home"}
OFFER = {"Heating": "lead", "tumble-dryer": "dryer", "washer-dryer": "dryer", "electric-car-charging-home": "ev"}

# ------------------------------------------------------------------ data
apps = []
for r in csv.DictReader(open(DATA, encoding="utf-8")):
    f = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
    a = dict(name=r["appliance"], slug=r["slug"], cat=r["category"], mode=r["mode"], d=f("default"), lo=f("min"), hi=f("max"),
             mins=f("mins_per_use"), uses=f("uses_per_week"), duty=f("duty") or 1.0, mo=int(float(r["months_per_year"] or 12)),
             source=r["source"], note=r["note"])
    verb, noun = PHRASE.get(a["slug"], ("run", ("an " if a["name"][0].lower() in "aeiou" else "a ") + a["name"].lower()))
    a["verb"], a["noun"] = verb, noun
    a["unit"] = "cycle" if a["mode"] == "cycle" else UNIT.get(a["slug"], "use")
    if a["mode"] == "power":
        a["kwh_use"] = a["d"] / 1000 * a["mins"] / 60 * a["duty"]
        a["kwh_year"] = a["kwh_use"] * a["uses"] * 52 * a["mo"] / 12
    elif a["mode"] == "cycle":
        a["kwh_use"] = a["d"]; a["kwh_year"] = a["d"] * a["uses"] * 52 * a["mo"] / 12
    else:
        a["kwh_use"] = None; a["kwh_year"] = a["d"]
    a["year_p"] = a["kwh_year"] * R
    a["use_p"] = a["kwh_use"] * R if a["kwh_use"] is not None else None
    a["title_q"] = f"How much does it cost to {verb} {noun}?"
    apps.append(a)
by_slug = {a["slug"]: a for a in apps}
cats = []
for a in apps:
    if a["cat"] not in cats: cats.append(a["cat"])
cat_slug = {c: "category-" + slugify(c) for c in cats}

def headline(a):
    if a["mode"] == "annual":
        return f'<span data-kwhy="{a["kwh_year"]:.4f}">{pounds(a["year_p"])} a year</span>'
    return f'<span data-kwh="{a["kwh_use"]:.5f}" data-unit="{a["unit"]}">{money(a["use_p"])} per {a["unit"]}</span>'

# ------------------------------------------------------------------ layout
def page(title, desc, path, body, extra_head=""):
    canon = SITE_URL + ("/" if path == "" else "/" + path)
    banner = '<div class="preview">Preview build: ads, partner links and email sign-up are placeholders.</div>' if PREVIEW else ""
    return f"""<!DOCTYPE html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{canon}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DM+Sans:opsz,wght@9..40,400;9..40,500;9..40,700;9..40,800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css?v={V_CSS}">
{extra_head}
</head>
<body>
{banner}
<header><div class="bar"><a class="logo" href="{link('')}">Run<span>Costs</span></a>
<button class="ratechip" id="rateChip" type="button">{R:.2f}p/kWh</button></div></header>
<main>
{body}
</main>
<footer>
<p><a href="{link('how-we-calculate')}">How we calculate</a> · <a href="{link('about')}">About</a> · <a href="{link('privacy')}">Privacy &amp; cookies</a></p>
<p>Costs use the {esc(CAP['label'])} {esc(NEXT)} Your rate may differ: tap the rate at the top of any page to use your own. Figures are estimates for typical appliances; check your appliance's label for its actual power.</p>
</footer>
<dialog id="rateDlg"><div class="dlg">
<h2 style="margin-top:0">Your electricity unit rate</h2>
<p class="note">This is the pence per kWh on your bill or app. Don't use the standing charge: you pay that whether an appliance is on or not. On Economy 7 or an EV tariff, use the rate for the time the appliance runs.</p>
<p><input id="rateInput" type="number" step="0.01" min="1" max="200" inputmode="decimal"> p/kWh</p>
<p class="note">Default: {esc(CAP['label'])} {R}p/kWh.</p>
<div class="row"><button class="btn solid" id="rateSave" type="button">Use this rate</button>
<button class="btn" id="rateReset" type="button">Reset to price cap</button>
<button class="btn" id="rateClose" type="button">Close</button></div>
</div></dialog>
<script>window.RC_CAP={json.dumps({"rate": R, "label": CAP["label"]})};</script>
<script src="calc.js?v={V_JS}"></script>
</body>
</html>"""

def email_box():
    if not SHOW_EMAIL: return ""
    return """<div class="card" style="margin-top:26px"><b>Get an email when the price cap changes</b>
<p class="note" style="margin:4px 0 0">One email a quarter showing what your appliances will cost under the new rates.</p>
<form class="email" data-email><input type="email" placeholder="you@example.com" aria-label="Email address" required><button class="btn solid">Notify me</button></form><div class="msg"></div></div>"""

def ad(label): return "" if not SHOW_ADS else f'<div class="slot"><b>Ad slot</b>{label}</div>'

def offer_box(a):
    if not SHOW_OFFERS: return ""
    kind = OFFER.get(a["slug"]) or OFFER.get(a["cat"]) or "plug"
    if kind == "lead":
        return """<div class="offer"><span class="tag">Lead form placeholder</span>
<p><b>Spending a lot on electric heating?</b> A heat pump delivers roughly three times the heat per kWh. Get free quotes from approved local installers.</p>
<button class="btn solid" type="button" data-proto>Get quotes</button><div class="msg"></div></div>"""
    if kind == "dryer":
        return """<div class="offer"><span class="tag">Affiliate placeholder</span>
<p><b>Switch to a heat pump dryer:</b> at around 1.8 kWh a cycle it would cost about <b id="hpCost"></b> a year at your usage, saving roughly <b id="hpSave"></b>.</p>
<button class="btn solid" type="button" data-proto>See heat pump dryers</button><div class="msg"></div></div>"""
    if kind == "ev":
        return """<div class="offer"><span class="tag">Affiliate placeholder</span>
<p><b>Charging at the standard rate?</b> EV tariffs offer cheap overnight electricity. Enter your off-peak rate with the rate button to see the difference.</p>
<button class="btn solid" type="button" data-proto>Compare EV tariffs</button><div class="msg"></div></div>"""
    return f"""<div class="offer"><span class="tag">Affiliate placeholder</span>
<p><b>Want your real figure?</b> A smart plug with energy monitoring shows exactly what your {esc(a['noun'].split(' ',1)[-1] if a['noun'].startswith(('a ','an ')) else a['noun'])} uses.</p>
<button class="btn solid" type="button" data-proto>See energy-monitoring plugs</button><div class="msg"></div></div>"""

# ------------------------------------------------------------------ appliance pages
def auto_intro(a):
    seasonal = f", for {a['mo']} months of the year" if a["mode"] != "annual" and a["mo"] < 12 else ""
    if a["mode"] == "power":
        rng = f" ({a['lo']:,.0f}–{a['hi']:,.0f}W depending on the model)" if a["lo"] != a["hi"] else ""
        freq = f"{a['uses']:g} {a['unit']}{'s' if a['uses'] != 1 else ''} a week"
        bare = a['noun'].split(' ',1)[1] if a['noun'].startswith(('a ','an ')) else a['noun']
        first = (f"Charging {a['noun']} typically draws about {a['d']:,.0f} watts{rng}. " if a["verb"] == "charge"
                 else f"A typical {bare} uses about {a['d']:,.0f} watts{rng}. ")
        return (first +
                f"Used for {mins(a['mins'])} per {a['unit']}, {freq}{seasonal}, it costs about {money(a['use_p'])} per {a['unit']} "
                f"and {pounds(a['year_p'])} a year at the current price cap rate.")
    if a["mode"] == "cycle":
        return (f"A typical {a['name'].lower()} uses about {a['d']:g} kWh per cycle ({a['lo']:g}–{a['hi']:g} kWh depending on the model and programme). "
                f"That's about {money(a['use_p'])} a cycle, or {pounds(a['year_p'])} a year at {a['uses']:g} cycles a week, at the current price cap rate.")
    return (f"A typical {a['name'].lower()} uses about {a['d']:g} kWh a year ({a['lo']:g}–{a['hi']:g} kWh depending on size and efficiency). "
            f"At the current price cap rate that's about {pounds(a['year_p'])} a year, or {pounds(a['year_p']/12)} a month.")

def faqs(a):
    q = []
    noun = a["noun"]
    if a["mode"] == "power":
        hour = a["d"] / 1000 * a["duty"] * R
        q.append((f"How much does it cost to {a['verb']} {noun} per hour?",
                  f"At {R}p/kWh, a {a['d']:g}W model costs about {money(hour)} an hour" + (f", allowing for it running at full power about {a['duty']:.0%} of the time." if a["duty"] < 1 else " while it's running.")))
    if a["mode"] != "annual":
        q.append((f"How much does it cost to {a['verb']} {noun} per year?",
                  f"About {pounds(a['year_p'])} a year, based on {auto_usage(a)}. Change the sliders above to match how you use yours."))
    else:
        q.append((f"How much does it cost to {a['verb']} {noun} per month?", f"About {pounds(a['year_p']/12)} a month for a model using {a['d']:g} kWh a year, at {R}p/kWh."))
    q.append(("Is the standing charge included?", "No. You pay the standing charge every day whether or not the appliance is used, so it isn't part of the cost of running it."))
    q.append((f"How do I find my {noun.split(' ',1)[1] if noun.startswith(('a ','an ')) else noun}'s actual power use?",
              "Check the rating label, plug or manual for the wattage, or the energy label for kWh figures. A plug-in energy monitor shows exactly what it uses."))
    return q

def auto_usage(a):
    if a["mode"] == "power":
        s = f"{mins(a['mins'])} per {a['unit']}, {a['uses']:g} {a['unit']}{'s' if a['uses'] != 1 else ''} a week"
    else:
        s = f"{a['uses']:g} cycles a week"
    return s + (f", {a['mo']} months a year" if a["mo"] < 12 else "")

def similar(a, n=6):
    pool = [b for b in apps if b["cat"] == a["cat"] and b is not a]
    pool.sort(key=lambda b: abs(b["year_p"] - a["year_p"]))
    pick = sorted(pool[:n] + [a], key=lambda b: -b["year_p"])
    def row(b):
        name = f'<b>{esc(b["name"])} (this page)</b>' if b is a else f'<a href="{link(b["slug"])}">{esc(b["name"])}</a>'
        return (f'<tr data-name="{esc(b["name"].lower())}" data-year="{b["year_p"]:.2f}"><td>{name}</td><td class="n">{headline(b)}</td>'
                f'<td class="n"><span data-kwhy="{b["kwh_year"]:.4f}">{pounds(b["year_p"])} a year</span></td></tr>')
    head = ('<thead><tr><th><button type="button" class="sortbtn th" data-key="name" data-dir="asc">Appliance <span class="arr">↕</span></button></th>'
            '<th class="n">Typical cost</th><th class="n"><button type="button" class="sortbtn th on" data-key="year" data-dir="desc">Per year <span class="arr">▼</span></button></th></tr></thead>')
    return f'<table>{head}<tbody class="sortable">{"".join(row(b) for b in pick)}</tbody></table>'

def appliance_page(a):
    data = {"mode": a["mode"], "duty": a["duty"], "mo": a["mo"], "unit": a["unit"], "offpeak": a["slug"] in OFFPEAK}
    if a["mode"] == "power":
        span = a["hi"] - a["lo"]
        wstep = 1 if span <= 20 else 5 if span <= 200 else 10 if span <= 1000 else 50 if span <= 4000 else 100
        mmax = max(a["mins"] * 3, 30)
        mmax = 1440 if a["mins"] >= 480 else min(mmax, 720)
        mstep = 0.5 if a["mins"] < 5 else 1 if mmax <= 60 else 5 if mmax <= 240 else 15
        data.update(w=[a["lo"], a["hi"], a["d"], wstep], m=[mstep, mmax, a["mins"], mstep], u=[1, max(14, a["uses"] * 2), a["uses"], 1])
    elif a["mode"] == "cycle":
        data.update(k=[a["lo"], a["hi"], a["d"], 0.05], u=[1, 14, a["uses"], 1])
    else:
        data.update(y=[a["lo"], a["hi"], a["d"], 5])
    intro = INTRO.get(a["slug"])
    tips = TIPS.get(a["slug"], CAT_TIPS[a["cat"]])
    fq = faqs(a)
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in fq]}
    crumbs_ld = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "All appliances", "item": SITE_URL + "/"},
        {"@type": "ListItem", "position": 2, "name": a["cat"], "item": SITE_URL + "/" + cat_slug[a["cat"]]},
        {"@type": "ListItem", "position": 3, "name": a["name"]}]}
    head = f'<script type="application/ld+json">{json.dumps(ld)}</script><script type="application/ld+json">{json.dumps(crumbs_ld)}</script>'
    if a["mode"] == "annual":
        lab, big, sub = "Cost per year", pounds(a["year_p"]), f"About {pounds(a['year_p']/12)} a month at {R:.2f}p/kWh."
    else:
        lab, big = f"Cost per {a['unit']}", money(a["use_p"])
        sub = f"About {pounds(a['year_p'])} a year at {auto_usage(a)}."
    note = f'<p><b>Worth knowing:</b> {esc(a["note"].rstrip('.'))}.</p>' if a["note"] else ""
    body = f"""
<div class="crumbs"><a href="{link('')}">All appliances</a> › <a href="{link(cat_slug[a['cat']])}">{esc(a['cat'])}</a> › {esc(a['name'])}</div>
<h1>{esc(a['title_q'])}</h1>
<p class="lede">{esc(intro) if intro else esc(auto_intro(a))}</p>
<div class="two">
 <div>
  <div class="answer" aria-live="polite"><div class="lab" id="ansLab">{lab}</div><div class="big" id="ansBig">{big}</div><div class="sub" id="ansSub">{esc(sub)}</div></div>
  <div class="card" style="margin-top:12px"><table class="costs" id="tbl"></table>
  <p class="note" style="margin-bottom:0">Standing charge not included.</p></div>
 </div>
 <div class="card"><b>Adjust for yours</b>
  <div id="controls"><noscript><p class="note">Turn on JavaScript to adjust the figures.</p></noscript></div>
  <div class="ctl"><label>Your unit rate<output id="rateNow">{R:.2f}p/kWh</output></label><small id="rateWhat">{esc(CAP['label'])}</small>{('<small class="next">' + esc(NEXT) + '</small>') if NEXT else ''}
  <button class="btn" type="button" data-rate style="margin-top:8px">Change rate</button></div>
  {('<div class="ctl"><label for="opRate">Your off-peak rate<output id="opNow">not set</output></label><small>Usually runs overnight on Economy 7 or an EV tariff. Enter your night rate from your bill or app; leave blank to use the rate above.</small><div class="row" style="margin-top:6px"><input id="opRate" type="number" step="0.01" min="1" max="200" inputmode="decimal" style="width:110px;padding:9px 10px;border:1px solid var(--line);border-radius:8px;font:inherit;font-weight:700"> <span style="align-self:center">p/kWh</span></div></div>') if a["slug"] in OFFPEAK else ''}
  <button class="btn" type="button" id="resetBtn">Reset to typical</button>
 </div>
</div>
{offer_box(a)}
{ad("Display ad (in-content)")}
<h2>About these figures</h2>
{('<p>' + esc(auto_intro(a)) + '</p>') if intro else ''}
{note}
<p class="note">Source for the typical figure: {esc(a['source'])}. See <a href="{link('how-we-calculate')}">how we calculate</a>.</p>
<h2>Ways to cut the cost</h2>
<ul class="tips">{''.join(f'<li>{esc(t)}</li>' for t in tips)}</ul>
<h2>Compare with similar {esc(a['cat'].lower())} costs</h2>
<div class="sortbar">Sort by <button type="button" class="sortbtn on" data-key="year" data-dir="desc">Cost per year <span class="arr">▼</span></button><button type="button" class="sortbtn" data-key="name" data-dir="asc">Name A–Z <span class="arr">↕</span></button></div><div class="card">{similar(a)}</div>
<h2>Questions</h2>
<div class="faq">{''.join(f'<details><summary>{esc(q)}</summary><p>{esc(ans)}</p></details>' for q, ans in fq)}</div>
{email_box()}
<script type="application/json" id="appdata">{json.dumps(data)}</script>"""
    who = a["noun"]
    desc = (f"What it costs to {a['verb']} {who} in the UK: about {big} per {a['unit']}" if a["mode"] != "annual" else f"What it costs to run {who} in the UK: about {big} a year") + \
           f" at the {CAP['period']} price cap. Adjust for your own model, usage and tariff."
    title = f"How much does it cost to {a['verb']} {who}? (UK {CAP['period'][-4:]}) – {SITE_NAME}"
    return page(title, desc, a["slug"], body, head)

# ------------------------------------------------------------------ index pages
def cat_list(c, limit=None):
    items = sorted([a for a in apps if a["cat"] == c], key=lambda a: -a["year_p"])
    lis = "".join(f'<li data-name="{esc(a["name"].lower())}" data-year="{a["year_p"]:.2f}"><a href="{link(a["slug"])}">{esc(a["name"])}</a><span>{headline(a)}</span></li>' for a in items[:limit])
    return f'<section><h3><a href="{link(cat_slug[c])}">{esc(c)}</a></h3><ul class="sortable">{lis}</ul></section>'

def home():
    top = sorted([a for a in apps if a["slug"] not in OFFPEAK], key=lambda a: -a["year_p"])[:10]
    toprows = "".join(f'<tr><td><a href="{link(a["slug"])}">{esc(a["name"])}</a></td><td class="n"><span data-kwhy="{a["kwh_year"]:.4f}">{pounds(a["year_p"])} a year</span></td></tr>' for a in top)
    search_items = "".join(f'<a class="tile" href="{link(a["slug"])}" data-n="{esc(a["name"].lower())} {esc(a["cat"].lower())}"><div class="n">{esc(a["name"])}</div><div class="c">{headline(a)}</div></a>' for a in apps)
    body = f"""
<h1>How much does it cost to run?</h1>
<p class="lede">Running costs for {len(apps)} household appliances at <b data-rateval>{R:.2f}p/kWh</b>. Pick one, then adjust for your own model, usage and tariff.</p>
{('<p class="nextbox">' + esc(NEXT) + '</p>') if NEXT else ''}
<input class="search" id="q" type="search" placeholder="Search appliances, e.g. air fryer" aria-label="Search appliances">
<div class="grid" id="results" hidden>{search_items}</div>
<div id="browse">
<div class="sortbar">Sort by <button type="button" class="sortbtn on" data-key="year" data-dir="desc">Cost per year <span class="arr">▼</span></button><button type="button" class="sortbtn" data-key="name" data-dir="asc">Name A–Z <span class="arr">↕</span></button></div>
<div class="cats">{''.join(cat_list(c) for c in cats)}</div>
{ad("Display ad (homepage)")}
<h2>The biggest costs in a typical home</h2>
<div class="card"><table>{toprows}</table><p class="note" style="margin-bottom:0">Typical usage at the standard rate; heating items assume winter use only. Storage heaters and EV charging are left out because they usually run on cheaper off-peak rates.</p></div>
</div>
{email_box()}
<script>
(function(){{var q=document.getElementById("q"),r=document.getElementById("results"),b=document.getElementById("browse");
q.addEventListener("input",function(){{var t=q.value.trim().toLowerCase();r.hidden=!t;b.hidden=!!t;
r.querySelectorAll(".tile").forEach(function(el){{el.style.display=el.dataset.n.indexOf(t)>-1?"":"none"}})}})}})();
</script>"""
    return page(f"How much does it cost to run? UK appliance running costs {CAP['period'][-4:]} – {SITE_NAME}",
                f"Find out what {len(apps)} household appliances cost to run in the UK at the current Ofgem price cap, then adjust for your own usage and tariff.",
                "", body)

def category(c):
    items = sorted([a for a in apps if a["cat"] == c], key=lambda a: -a["year_p"])
    rows = "".join(f'<tr data-name="{esc(a["name"].lower())}" data-year="{a["year_p"]:.2f}"><td><a href="{link(a["slug"])}">{esc(a["name"])}</a></td><td class="n">{headline(a)}</td><td class="n"><span data-kwhy="{a["kwh_year"]:.4f}">{pounds(a["year_p"])} a year</span></td></tr>' for a in items)
    body = f"""
<div class="crumbs"><a href="{link('')}">All appliances</a> › {esc(c)}</div>
<h1>{esc(c)} appliance running costs</h1>
<p class="lede">What {len(items)} {esc(c.lower())} appliances cost to run at <b data-rateval>{R:.2f}p/kWh</b>, most expensive per year first. Tap a column heading to re-order, or an appliance to adjust for your own usage.</p>
<div class="sortbar">Sort by <button type="button" class="sortbtn on" data-key="year" data-dir="desc">Cost per year <span class="arr">▼</span></button><button type="button" class="sortbtn" data-key="name" data-dir="asc">Name A–Z <span class="arr">↕</span></button></div>
<div class="card"><table><thead><tr><th><button type="button" class="sortbtn th" data-key="name" data-dir="asc">Appliance <span class="arr">↕</span></button></th><th class="n">Typical cost</th><th class="n"><button type="button" class="sortbtn th on" data-key="year" data-dir="desc">Per year <span class="arr">▼</span></button></th></tr></thead><tbody class="sortable">{rows}</tbody></table></div>
{ad("Display ad (category)")}
<h2>Ways to cut {esc(c.lower())} costs</h2>
<ul class="tips">{''.join(f'<li>{esc(t)}</li>' for t in CAT_TIPS[c])}</ul>"""
    return page(f"{c} appliance running costs (UK) – {SITE_NAME}",
                f"Running costs for {len(items)} {c.lower()} appliances in the UK at the current price cap, from most to least expensive.",
                cat_slug[c], body)

def simple(path, title, h1, inner, desc):
    return page(f"{title} – {SITE_NAME}", desc, path, f'<div class="crumbs"><a href="{link("")}">All appliances</a> › {esc(h1)}</div><h1>{esc(h1)}</h1><div class="card">{inner}</div>')

METHOD = f"""<p><b>Appliances measured in watts:</b> cost = power (kW) × hours used × share of time at full power × your unit rate. Thermostatic appliances such as ovens and heaters switch on and off, so each page states the share it assumes.</p>
<p><b>Appliances that run in cycles</b> (washing machines, dishwashers, tumble dryers): cost = kWh per cycle × your unit rate. Use the figure on your energy label for accuracy.</p>
<p><b>Always-on appliances</b> (fridges and freezers): cost = kWh per year from the energy label × your unit rate.</p>
<p><b>Seasonal appliances:</b> heaters, dehumidifiers and fans are counted only for the months they're typically used. You can change this on each page.</p>
<p><b>Unit rate:</b> the default is the {esc(CAP['label'])}: {R}p/kWh. Fixed, Economy 7, EV and other time-of-use tariffs, and regional rates, differ, so you can enter your own; we remember it on your device.</p>
<p><b>Standing charge:</b> not included, because you pay it whether the appliance is used or not.</p>
<p><b>Typical figures:</b> default wattages come from the Centre for Sustainable Energy's "What uses watt?" table where it lists the appliance, and from typical manufacturer ranges otherwise. Each page names its source.</p>
<p style="margin-bottom:0">Last updated {TODAY}.</p>"""
ABOUT = f"""<p>{SITE_NAME} answers one question for everyday household appliances: what does it cost to run? Every page starts from typical figures, then lets you set your own appliance's power, how you use it and your own electricity rate.</p>
<p style="margin-bottom:0">Some pages contain adverts and links to partners, which may pay us a commission. This never changes the running-cost figures.</p>"""
PRIVACY = """<p><b>Placeholder: needs a proper policy before launch.</b></p>
<p>The calculator stores your chosen electricity rate in your browser so it's remembered between pages. It never leaves your device.</p>
<p style="margin-bottom:0">Advertising, analytics and email sign-up will be described here when they're added, along with a cookie consent banner where required.</p>"""

# ------------------------------------------------------------------ write
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
def w(name, s): open(os.path.join(OUT, name), "w", encoding="utf-8").write(s)
for f in ("style.css", "calc.js"): shutil.copy(os.path.join(HERE, "src", f), OUT)
# Files served as-is (e.g. Google verification)
for f in os.listdir(os.path.join(HERE, "src", "static")): shutil.copy(os.path.join(HERE, "src", "static", f), OUT)
w("index.html", home())
for c in cats: w(cat_slug[c] + ".html", category(c))
for a in apps: w(a["slug"] + ".html", appliance_page(a))
w("how-we-calculate.html", simple("how-we-calculate", "How we calculate", "How we calculate running costs", METHOD, "How " + SITE_NAME + " works out appliance running costs."))
w("about.html", simple("about", "About", "About " + SITE_NAME, ABOUT, "About " + SITE_NAME + "."))
w("privacy.html", simple("privacy", "Privacy and cookies", "Privacy and cookies", PRIVACY, "Privacy and cookie information."))
w("404.html", page("Page not found – " + SITE_NAME, "Page not found.", "404", f'<h1>Page not found</h1><p><a href="{link("")}">See all appliances</a></p>'))
urls = [""] + [cat_slug[c] for c in cats] + [a["slug"] for a in apps] + ["how-we-calculate", "about"]
w("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
  "".join(f"  <url><loc>{SITE_URL}/{u}</loc><lastmod>{TODAY}</lastmod></url>\n" for u in urls) + "</urlset>\n")
w("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")
print(f"Built {len(os.listdir(OUT))} files into {OUT}")
