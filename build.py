#!/usr/bin/env python3
"""Builds the Diamond Ranch Farmstead site into _site/.

No dependencies. Usage:
    python3 build.py                 # base path from SITE_BASE env (default "")
    SITE_BASE=/diamond-ranch-farmstead python3 build.py

Page sources live in src/pages/. Each starts with a small header:
    title: Page title
    description: Meta description
    path: /goats/
    ---
followed by HTML. Tokens like {{email}} come from site.json, and
<!-- render:NAME --> blocks are filled from data/animals.json.
"""
import hashlib
import html
import json
import os
import re
import shutil
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "_site"
SITE = json.loads((ROOT / "site.json").read_text())
DATA = json.loads((ROOT / "data" / "animals.json").read_text())
BASE = os.environ.get("SITE_BASE", "").rstrip("/")
CSS_VERSION = hashlib.md5((ROOT / "assets" / "style.css").read_bytes()).hexdigest()[:8]

STATUS_LABEL = {"available": "Available", "reserved": "Reserved", "sold": "Sold"}


def esc(value):
    return html.escape(str(value or ""))


def url(path):
    return BASE + path


def photo_or_mark(item, alt):
    if item.get("photo"):
        return (f'<img src="{url("/assets/img/" + item["photo"])}" alt="{esc(alt)}" '
                f'loading="lazy" width="800" height="600">')
    return (f'<div class="no-photo"><img src="{url("/assets/img/logo-240.webp")}" alt="" width="240" height="240">'
            '<span>Photo coming soon</span></div>')


def status_tag(item):
    status = item.get("status", "available")
    return f'<span class="status status-{esc(status)}">{STATUS_LABEL.get(status, esc(status))}</span>'


def render_parents():
    rows = []
    for dog in DATA.get("gampr_parents", []):
        rows.append(
            f'<li class="animal"><a class="animal-link" href="{url("/dogs/" + dog["slug"] + "/")}">'
            f'{photo_or_mark(dog, dog["name"] + ", Armenian Gampr")}'
            f'<div class="animal-text"><h3>{esc(dog["name"])}</h3>'
            f'<p>{esc(dog.get("health"))}</p><span class="row-link">Meet {esc(dog["name"])}</span></div></a></li>')
    return f'<ul class="animal-grid">{"".join(rows)}</ul>'


def fmt_date(iso):
    if not iso:
        return ""
    y, m, d = (int(x) for x in iso.split("-"))
    months = ["January", "February", "March", "April", "May", "June", "July",
              "August", "September", "October", "November", "December"]
    return f"{months[m - 1]} {d}, {y}"


def pedigree_cells(node, gen, row, cells, max_gen=3):
    """Lay a pedigree out on a grid: gen 1..3 columns, 8 rows. Parent spans 4, grandparent 2."""
    span = 2 ** (max_gen - gen)
    role = "Sire" if (row // span) % 2 == 0 else "Dam"
    if node:
        reg = f'<span class="ped-reg">{esc(node["reg"])}</span>' if node.get("reg") else ""
        inner = f'<span class="ped-role">{role}</span><span class="ped-name">{esc(node["name"])}</span>{reg}'
        cls = "ped-cell"
    else:
        inner = ""
        cls = "ped-cell ped-empty"
    cells.append(f'<div class="{cls}" style="grid-column:{gen};grid-row:{row + 1} / span {span}">{inner}</div>')
    if gen < max_gen:
        half = span // 2
        pedigree_cells((node or {}).get("sire"), gen + 1, row, cells, max_gen)
        pedigree_cells((node or {}).get("dam"), gen + 1, row + half, cells, max_gen)


def render_pedigree(ped):
    if not any((ped.get(k) or {}).get("sire") or (ped.get(k) or {}).get("dam") for k in ("sire", "dam")):
        rows = []
        for role in ("sire", "dam"):
            node = ped.get(role)
            if node:
                reg = f'<span class="ped-reg">{esc(node["reg"])}</span>' if node.get("reg") else ""
                rows.append(f'<div class="ped-cell ped-parent"><span class="ped-role">{role.title()}</span>'
                            f'<span class="ped-name">{esc(node["name"])}</span>{reg}</div>')
        return f'<div class="ped-parents">{"".join(rows)}</div>'
    cells = []
    pedigree_cells(ped.get("sire"), 1, 0, cells)
    pedigree_cells(ped.get("dam"), 1, 4, cells)
    head = ('<div class="ped-head" style="grid-column:1">Parents</div>'
            '<div class="ped-head" style="grid-column:2">Grandparents</div>'
            '<div class="ped-head" style="grid-column:3">Great-grandparents</div>')
    return f'<div class="pedigree" role="table" aria-label="Pedigree">{head}<div class="ped-grid">{"".join(cells)}</div></div>'


def ext_link(href, label):
    return (f'<a class="ext-link" href="{esc(href)}" target="_blank" rel="noopener noreferrer">'
            f'{label}<span class="visually-hidden"> (opens in a new window)</span></a>')


def render_videos(vids):
    if not vids:
        return ""
    return '<div class="stop-videos">' + "".join(
        f'<figure><video controls playsinline preload="none" '
        f'poster="{url("/assets/img/" + esc(v["poster"]))}" aria-label="{esc(v.get("caption"))}">'
        f'<source src="{url("/assets/" + esc(v["src"]))}" type="video/mp4"></video>'
        f'<figcaption>{esc(v.get("caption", ""))}</figcaption></figure>' for v in vids) + "</div>"


def render_dog_litter(dog):
    lit = dog.get("litter")
    if not lit:
        return ""
    photos = DATA.get("past_litter_photos", [])
    items = "".join(
        f'<li><img src="{url("/assets/img/" + esc(p["photo"]))}" alt="{esc(p.get("alt"))}" loading="lazy" width="900" height="675"></li>'
        for p in photos)
    return (f'<section class="band" id="litter"><h2>{esc(lit["title"])}</h2><p>{esc(lit.get("text"))}</p>'
            f'{render_videos(lit.get("videos"))}<ul class="gallery litter-gallery">{items}</ul></section>')


def render_journey(dog):
    stops = dog.get("journey") or []
    if not stops:
        return ""
    items = []
    for i, stop in enumerate(stops, 1):
        media = ""
        if stop.get("photos"):
            media = '<ul class="stop-photos">' + "".join(
                f'<li><img src="{url("/assets/img/" + esc(ph["photo"]))}" alt="{esc(ph.get("alt"))}" loading="lazy"></li>'
                for ph in stop["photos"]) + "</ul>"
        vids = stop.get("videos") or ([stop["video"]] if stop.get("video") else [])
        if vids:
            media += '<div class="stop-videos">' + "".join(
                f'<figure><video controls playsinline preload="none" '
                f'poster="{url("/assets/img/" + esc(v["poster"]))}" aria-label="{esc(v.get("caption") or v.get("label"))}">'
                f'<source src="{url("/assets/" + esc(v["src"]))}" type="video/mp4"></video>'
                f'<figcaption>{esc(v.get("caption", ""))}</figcaption></figure>' for v in vids) + "</div>"
        items.append(
            f'<li class="stop"><span class="stop-num" aria-hidden="true">{i}</span>'
            f'<p class="stop-place">{esc(stop.get("place"))}</p><h3>{esc(stop.get("title"))}</h3>'
            f'<p>{esc(stop.get("text"))}</p>{media}</li>')
    return (f'<section class="band journey"><h2>{esc(dog["name"])}\'s journey</h2>'
            f'<p class="journey-route">{esc(dog.get("journey_intro", ""))}</p>'
            f'<ol class="stops">{"".join(items)}</ol></section>')


def dog_page(dog):
    name = dog["name"]
    facts = [("Registered name", esc(dog.get("registered_name"))),
             ("AGCA registration", esc(dog.get("reg"))),
             ("Sex", esc(dog.get("sex"))),
             ("Born", fmt_date(dog.get("born"))),
             ("Bred by", esc(dog.get("bred_by")))]
    facts_html = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in facts if v)
    links = []
    if dog.get("embark"):
        links.append(ext_link(dog["embark"], "Embark DNA profile"))
    if dog.get("ofa"):
        links.append(ext_link(dog["ofa"], "OFA health records"))
    if dog.get("agca"):
        links.append(ext_link(dog["agca"], "Breeder profile on Gampr.org"))
    links_html = f'<div class="ext-links">{"".join(links)}</div>' if links else ""
    gallery = dog.get("gallery") or []
    gal_html = ""
    if gallery:
        imgs = "".join(
            f'<li><img src="{url("/assets/img/" + esc(g["photo"]))}" alt="{esc(g.get("alt"))}" '
            f'loading="lazy" width="1200" height="900"></li>' for g in gallery)
        cls = f"count-{len(gallery)}" if len(gallery) <= 3 else "count-many"
        gal_html = f'<ul class="dog-gallery {cls}">{imgs}</ul>'
    ped = dog.get("pedigree") or {}
    ped_note = ""
    if not any((ped.get(k) or {}).get("sire") for k in ("sire", "dam")):
        ped_note = '<p class="ped-note">Her registration lists her parents only.</p>' if dog.get("sex") == "Female" \
            else '<p class="ped-note">His registration lists his parents only.</p>'
    body = f'''
<nav class="crumbs" aria-label="Breadcrumb"><a href="{url("/gampr-puppies/")}">Gamprs</a> <span aria-hidden="true">/</span> {esc(name)}</nav>
<section class="page-head dog-head">
  <h1>{esc(name)}</h1>
  <p class="dog-regname">{esc(dog.get("registered_name"))}</p>
  <p class="lede">{esc(dog.get("summary"))}</p>
  {"".join(f'<p class="dog-about">{esc(t)}</p>' for t in dog.get("about", []))}
</section>
<section class="band dog-photos">
  {gal_html}
</section>
{f'<section class="band"><h2>Videos</h2>{render_videos(dog.get("videos"))}</section>' if dog.get("videos") else ""}
{render_journey(dog)}
{render_dog_litter(dog)}
<section class="band two-col dog-info">
  <div>
    <h2>Registration</h2>
    <dl class="facts">{facts_html}</dl>
  </div>
  <div>
    <h2>Health testing</h2>
    <p>{esc(dog.get("health"))}</p>
    {links_html}
  </div>
</section>
<section class="band">
  <h2>Pedigree</h2>
  {ped_note}
  {render_pedigree(ped)}
</section>
<section class="band dog-cta">
  <p>Interested in a puppy from our program? <a class="button" href="{url("/gampr-puppies/")}#apply">Send a puppy application</a></p>
</section>'''
    meta = {"title": f"{name}, Armenian Gampr",
            "description": f"{name} ({dog.get('registered_name')}), an Armenian Gampr in the Diamond Ranch Farmstead breeding program in Hereford, Arizona. Photos, pedigree and health testing.",
            "path": f"/dogs/{dog['slug']}/", "slug": "dog", "section": "/gampr-puppies/"}
    return meta, body


def render_listing(key, empty_message, kind):
    items = DATA.get(key, [])
    if not items:
        return f'<div class="empty"><p>{empty_message}</p></div>'
    rows = []
    for item in items:
        facts = [item.get(f) for f in ("sex", "born", "registration") if item.get(f)]
        price = f'<p class="price">{esc(item["price"])}</p>' if item.get("price") else ""
        notes = f'<p>{esc(item["notes"])}</p>' if item.get("notes") else ""
        rows.append(
            f'<li class="animal">{photo_or_mark(item, item.get("name", kind))}'
            f'<div class="animal-text"><h3>{esc(item.get("name"))} {status_tag(item)}</h3>'
            f'<p class="facts">{esc(" · ".join(facts))}</p>{price}{notes}</div></li>')
    return f'<ul class="animal-grid">{"".join(rows)}</ul>'


def render_form(animal, hint="Acreage, livestock you need protected, fencing, experience with guardian dogs or goats, timing", ask="Tell us about your place and what you need"):
    return f'''
<form class="inquiry" action="https://api.web3forms.com/submit" method="POST">
  <input type="hidden" name="access_key" value="{esc(SITE['web3forms_access_key'])}">
  <input type="hidden" name="from_name" value="Diamond Ranch Farmstead website">
  <input type="hidden" name="subject" value="Website inquiry: {esc(animal)}">
  <input type="hidden" name="redirect" value="{esc(SITE['preview_url'] if SITE.get('preview') else SITE['url'])}{url('/thanks/')}">
  <input type="hidden" name="Interested in" value="{esc(animal)}">
  <input type="checkbox" name="botcheck" class="honey" style="display: none;" tabindex="-1" autocomplete="off" aria-hidden="true">
  <div class="field-row">
    <label>Your name<input name="Name" required autocomplete="name"></label>
    <label>Phone<input name="Phone" type="tel" autocomplete="tel"></label>
  </div>
  <label>Email<input name="email" type="email" required autocomplete="email"></label>
  <label>Where are you located?<input name="Location" placeholder="City and state"></label>
  <label>{esc(ask)}
    <textarea name="Message" rows="5" required placeholder="{esc(hint)}"></textarea>
  </label>
  <button type="submit">Send inquiry</button>
  <p class="form-note">We reply by email or phone.</p>
</form>'''


def render_gampr_application():
    def radios(name, opts):
        return '<div class="choices">' + "".join(
            f'<label class="choice"><input type="radio" name="{esc(name)}" value="{esc(o)}" required> {esc(o)}</label>'
            for o in opts) + "</div>"
    def area(name, label, hint="", rows=3, req=True):
        return (f'<label>{esc(label)}<textarea name="{esc(name)}" rows="{rows}"'
                f'{" required" if req else ""} placeholder="{esc(hint)}"></textarea></label>')
    nxt = (SITE['preview_url'] if SITE.get('preview') else SITE['url']) + url('/thanks/')
    return f"""
<form class="inquiry application" action="https://api.web3forms.com/submit" method="POST">
  <input type="hidden" name="access_key" value="{esc(SITE['web3forms_access_key'])}">
  <input type="hidden" name="from_name" value="Diamond Ranch Farmstead website">
  <input type="hidden" name="subject" value="Gampr puppy application">
  <input type="hidden" name="redirect" value="{esc(nxt)}">
  <input type="checkbox" name="botcheck" class="honey" style="display: none;" tabindex="-1" autocomplete="off" aria-hidden="true">
  <p class="form-note">This is the same questionnaire we go through with every buyer. It takes about 10 minutes. We'll follow up by phone.</p>

  <fieldset><legend>1. About you</legend>
    <div class="field-row">
      <label>Your name<input name="Name" required autocomplete="name"></label>
      <label>Farm or ranch name<input name="Farm name"></label>
    </div>
    <div class="field-row">
      <label>Email<input name="email" type="email" required autocomplete="email"></label>
      <label>Phone<input name="Phone" type="tel" required autocomplete="tel"></label>
    </div>
    <label>City and state where the dog will live<input name="Location" required placeholder="City, state"></label>
    {area("Other people on the application", "Anyone else on the application, such as a partner or co-breeder?", "Name, farm and location, and their role", 2, False)}
  </fieldset>

  <fieldset><legend>2. AGCA membership and breeding plans</legend>
    <p class="q">Are you a member of the Armenian Gampr Club of America? (Membership is required before pickup.)</p>
    {radios("AGCA membership", ["Already a member", "Will join at least one week before pickup", "Not yet decided"])}
    <p class="q">What are you looking for?</p>
    {radios("Purpose", ["A working guardian or companion", "A dog with breeding rights", "Not sure yet"])}
    {area("Breeding plans", "If you plan to breed: are you prepared to complete Embark testing, an AGCA working and physical evaluation, and OFA hips, elbows and patella before any breeding? Tell us about your plans.", "Leave blank if you don't plan to breed", 3, False)}
  </fieldset>

  <fieldset><legend>3. Your place</legend>
    {area("Livestock", "What livestock do you have now (type and roughly how many), and what do you plan to add?", "", 3)}
    {area("Fencing", "Describe your fencing: height, material, perimeter and paddocks, and where animals are kept at night. Do you use a GPS collar or fence, and is it backup or primary?", "", 3)}
    {area("Other dogs", "Other dogs on the property: breed, age, sex, spayed/neutered or intact, and their role.", "", 3)}
    {area("First 30 days", "Where will the puppy sleep and spend its first 30 days? How will you introduce it to your stock, especially young or vulnerable animals?", "", 3)}
    {area("Daily care", "Who is home during the day, and who will be the puppy's main handler?", "", 2)}
  </fieldset>

  <fieldset><legend>4. Training and care</legend>
    {area("Training", "What training methods do you use?", "", 2)}
    <label class="choice"><input type="checkbox" name="No e-collars or physical correction" value="Agreed" required> I won't use e-collars or physical correction, and I won't raise the puppy unsupervised as a "barn only" dog.</label>
    <label>Veterinarian name and city<input name="Veterinarian" required></label>
    <label class="choice"><input type="checkbox" name="Health updates" value="Agreed" required> I'll keep you informed of major health issues for the life of the dog.</label>
  </fieldset>

  <fieldset><legend>5. Pickup and timing</legend>
    <label>When would you like to bring a puppy home?<input name="Timing" required placeholder="For example, the January 2027 Dozer x Riley litter"></label>
    {area("Pickup", "Will you pick up in Hereford, AZ, or use a ground transporter? Name the transporter or meeting point if you know it.", "", 2)}
    <label class="choice"><input type="checkbox" name="Transport" value="Understood" required> I understand I arrange and pay for ground transport and any health certificate or vet work a transporter requires. Diamond Ranch Farmstead does not fly dogs.</label>
  </fieldset>

  <fieldset><legend>6. Anything else</legend>
    {area("Anything else", "Questions, concerns, or anything we should know?", "", 3, False)}
  </fieldset>

  <button type="submit">Send application</button>
  <p class="form-note">Read our <a href="{url('/terms-conditions/')}">sales terms</a> before you apply. We reply by email or phone.</p>
</form>"""


def render_gallery():
    photos = DATA.get("past_litter_photos", [])
    if not photos:
        return ""
    items = "".join(
        f'<li><img src="{url("/assets/img/" + esc(p["photo"]))}" alt="{esc(p.get("alt"))}" '
        f'loading="lazy" width="900" height="675"></li>' for p in photos)
    return (f'<section class="band"><h2>Puppies from Riley\'s first litter</h2>'
            f'<p>A few of the pups from Riley and Dozer\'s first litter, the same pairing as our litter due January 14–15, 2027. <a href="{url("/dogs/riley/")}#litter">See videos of the litter on Riley\'s page</a>.</p>'
            f'<ul class="gallery">{items}</ul></section>')


def render_planned():
    parents = {d["name"]: d for d in DATA.get("gampr_parents", [])}
    blocks = []
    for plan in DATA.get("planned_litters", []):
        pair = []
        for role, key in (("Sire", "sire"), ("Dam", "dam")):
            dog = parents.get(plan[key], {"name": plan[key]})
            pair.append(f'<figure>{photo_or_mark(dog, dog["name"] + ", Armenian Gampr")}'
                        f'<figcaption><strong>{esc(dog["name"])}</strong> {role}</figcaption></figure>')
        timing = f'<p class="planned-timing">{esc(plan["timing"])}</p>' if plan.get("timing") else ""
        note = f'<p>{esc(plan["note"])}</p>' if plan.get("note") else ""
        blocks.append(
            f'<div class="planned"><div class="planned-pair">{pair[0]}<span class="planned-x" aria-hidden="true">×</span>{pair[1]}</div>'
            f'<div class="planned-text"><h3>Upcoming litter: {esc(plan["sire"])} × {esc(plan["dam"])}</h3>{timing}{note}'
            f'<p>Meet both parents in Our breeding dogs below. Send an application to get on the waitlist for this litter, '
            f'and we\'ll contact you when puppies are on the way.</p>'
            f'<p class="hero-actions"><a class="button" href="#apply">Join the waitlist</a>'
            + (f' <a class="button button-quiet" href="{url("/litters/" + plan["slug"] + "/")}">Follow the litter</a>' if plan.get("slug") else "")
            + '</p></div></div>')
    return "".join(blocks)


def render_litters():
    if DATA.get("gampr_litters") or not DATA.get("planned_litters"):
        return render_listing(
            "gampr_litters",
            "No litter is on the ground right now. Send an application below to join the waitlist "
            "for our next litter, and we'll contact you when puppies are expected.",
            "Gampr litter") + render_planned()
    return render_planned()


def render_home_next():
    plans = DATA.get("planned_litters", [])
    if not plans:
        return ""
    plan = plans[0]
    timing = f' {esc(plan["timing"])}.' if plan.get("timing") else ""
    return (f'<p class="next-litter"><span class="sil sil-gampr" aria-hidden="true"></span>'
            f'<span>Next litter: <strong>{esc(plan["sire"])} × {esc(plan["dam"])}</strong>.{timing} '
            + (f'<a href="{url("/litters/" + plan["slug"] + "/")}">Follow the litter</a> · ' if plan.get("slug") else "")
            + f'<a href="{url("/gampr-puppies/")}#apply">Join the waitlist</a></span></p>')


def render_pets(key="pets"):
    rows = []
    for pet in DATA.get(key, []):
        photos = pet.get("photos") or []
        main = photo_or_mark(photos[0], photos[0].get("alt", pet["name"])) if photos else photo_or_mark({}, pet["name"])
        extra = ""
        if len(photos) > 1:
            extra = '<ul class="pet-more">' + "".join(
                f'<li><img src="{url("/assets/img/" + esc(ph["photo"]))}" alt="{esc(ph.get("alt"))}" loading="lazy"></li>'
                for ph in photos[1:]) + "</ul>"
        about = f'<p>{esc(pet["about"])}</p>' if pet.get("about") else ""
        rows.append(f'<li class="pet"><div class="pet-photo">{main}</div><div class="pet-text">'
                    f'<h3>{esc(pet["name"])}</h3>'
                    + (f'<p class="pet-kind">{esc(pet["kind"])}</p>' if pet.get("kind") else "")
                    + f'{about}{extra}{render_videos(pet.get("videos"))}</div></li>')
    return f'<ul class="pets">{"".join(rows)}</ul>'


def render_cats():
    cats = DATA.get("barn_cats") or {}
    about = f'<p>{esc(cats["about"])}</p>' if cats.get("about") else ""
    photos = cats.get("photos") or []
    if not photos:
        return about + '<div class="empty"><p>Barn cat photos coming soon.</p></div>'
    items = "".join(
        f'<li><img src="{url("/assets/img/" + esc(ph["photo"]))}" alt="{esc(ph.get("alt"))}" loading="lazy" width="900" height="675"></li>'
        for ph in photos)
    return about + f'<ul class="gallery">{items}</ul>'


RENDERERS = {
    "pets": render_pets,
    "horses": lambda: render_pets("horses"),
    "guardians": lambda: render_pets("guardians"),
    "cats": render_cats,
    "home-next": render_home_next,
    "gallery": render_gallery,
    "parents": render_parents,
    "litters": render_litters,
    "goats": lambda: render_listing(
        "goats",
        "No goats are listed right now. Ask about upcoming kids and we'll let you know what's coming.",
        "Nigerian Dwarf goat"),
    "sheep": lambda: render_listing(
        "sheep",
        "No sheep are listed right now. Ask about upcoming lambs and we'll let you know what's coming.",
        "Hair sheep"),
    "form-gampr": render_gampr_application,
    "form-goats": lambda: render_form("Nigerian Dwarf goats"),
    "form-sheep": lambda: render_form("Dorper Katahdin cross ewes (future)", "Your acreage, what you're looking for and roughly when", "Tell us what you're looking for"),
    "form-general": lambda: render_form("General question"),
    "form-eggs": lambda: render_form("Delaware eggs (notify when available)", "Eating eggs (pickup in Hereford) or hatching eggs (shipped), roughly how many, and your ZIP code for shipping", "What would you like when eggs are available?"),
}


NAV = [
    ("/", "Home"),
    ("/gampr-puppies/", "Gamprs"),
    ("/goats/", "Goats"),
    ("/sheep/", "Sheep"),
    ("/chickens/", "Chickens"),
    ("/ranch-life/", "Ranch life"),
    ("/about/", "About"),
    ("/contact/", "Contact"),
    ("https://shop.diamondranchfarmstead.com", "Shop"),
]


def parse_page(path):
    raw = path.read_text()
    head, body = raw.split("\n---\n", 1)
    meta = dict(line.split(": ", 1) for line in head.strip().splitlines())
    return meta, body


def fill(text):
    text = re.sub(r"<!-- render:([\w-]+) -->", lambda m: RENDERERS[m.group(1)](), text)
    tokens = dict(SITE)
    tokens.update({f"link_{k}": v for k, v in SITE["links"].items()})
    tokens["base"] = BASE
    tokens["year"] = str(date.today().year)
    return re.sub(r"\{\{(\w+)\}\}", lambda m: esc(tokens[m.group(1)]), text)


def layout(meta, body):
    path = meta["path"]
    title = meta["title"] if path == "/" else f'{meta["title"]} | {SITE["name"]}'
    current = ' aria-current="page"'
    nav = "".join(
        f'<li><a href="{p if p.startswith("http") else url(p)}"{current if p == meta.get("section", path) else ""}>{label}</a></li>'
        for p, label in NAV)
    robots = '<meta name="robots" content="noindex">' if SITE.get("preview") else ""
    banner = ('<div class="preview-banner">Preview of the new site. Not live yet.</div>'
              if SITE.get("preview") else "")
    schema = {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": SITE["name"],
        "description": SITE["tagline"],
        "url": SITE["url"],
        "email": SITE["email"],
        "telephone": SITE["phone"],
        "address": {"@type": "PostalAddress", "addressLocality": "Hereford",
                    "addressRegion": "AZ", "postalCode": "85615", "addressCountry": "US"},
        "areaServed": [{"@type": "AdministrativeArea", "name": n} for n in
                       ["Cochise County, Arizona", "Sierra Vista, Arizona", "Bisbee, Arizona",
                        "Tombstone, Arizona", "Benson, Arizona", "Tucson, Arizona",
                        "Southeast Arizona", "Arizona"]],
        "logo": SITE["url"] + "/assets/img/logo-240.png",
        "image": SITE["url"] + "/assets/img/og-image.jpg",
        "sameAs": list(SITE["links"].values()),
    }
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(meta["description"])}">
{robots}
<link rel="canonical" href="{SITE["url"]}{path}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(meta["description"])}">
<meta property="og:url" content="{SITE["url"]}{path}">
<meta property="og:type" content="website">
<meta property="og:image" content="{SITE["url"]}/assets/img/og-image.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#2b1a0e">
<link rel="icon" href="{url("/assets/favicon-32.png")}" type="image/png" sizes="32x32">
<link rel="apple-touch-icon" href="{url("/assets/apple-touch-icon.png")}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Rokkitt:wght@500;700;800&family=Libre+Franklin:ital,wght@0,400;0,600;1,400&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{url("/assets/style.css")}?v={CSS_VERSION}">
<script type="application/ld+json">{json.dumps(schema)}</script>
</head>
<body class="page-{meta.get("slug", "page")}">
{banner}
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <a class="brand" href="{url("/")}"><img src="{url("/assets/img/logo-240.webp")}" alt="" width="240" height="240"><span>Diamond Ranch Farmstead</span></a>
  <nav aria-label="Main"><ul>{nav}</ul></nav>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <div class="herd" aria-hidden="true">
    <span class="sil sil-rooster"></span><span class="sil sil-hen"></span>
    <span class="herd-gap"></span>
    <span class="sil sil-saguaro"></span>
    <span class="herd-gap"></span>
    <span class="sil sil-sheep"></span><span class="sil sil-doe"></span><span class="sil sil-billy"></span>
    <span class="sil sil-gampr"></span>
  </div>
  <svg class="ridge" viewBox="0 0 1200 90" preserveAspectRatio="none" aria-hidden="true"><path d="M0 90V62l70-14 60 10 90-30 55 16 70-28 45 12 85-26 60 22 50-8 80 30 70-18 95 20 60-12 85 22 60-16 75 18 90-8V90Z"/></svg>
  <div class="footer-inner">
    <div>
      <img class="footer-logo" src="{url("/assets/img/logo-240.webp")}" alt="Diamond Ranch Farmstead logo" width="240" height="240" loading="lazy">
      <p class="footer-name">Diamond Ranch Farmstead</p>
      <p>{esc(SITE["owners"])}<br>Hereford, Arizona, near Sierra Vista.<br>Serving southeast Arizona. Visits by appointment.</p>
    </div>
    <div>
      <p><a href="mailto:{esc(SITE["email"])}">{esc(SITE["email"])}</a><br>
      <a href="tel:{SITE["phone_link"]}">{esc(SITE["phone"])}</a></p>
    </div>
    <ul class="footer-links">
      <li><a href="{esc(SITE["links"]["facebook"])}">Facebook</a></li>
      <li><a href="{esc(SITE["links"]["instagram"])}">Instagram</a></li>
      <li><a href="{esc(SITE["links"]["youtube"])}">YouTube</a></li>
      <li><a href="{esc(SITE["links"]["shop"])}">Ranch shop</a></li>
      <li><a href="{url("/gampr-guide/")}">Gampr guide</a></li>
      <li><a href="{esc(SITE["links"]["agca"])}">AGCA breeder profile</a></li>
      <li><a href="{url("/terms-conditions/")}">Sales terms</a></li>
    </ul>
  </div>
  <p class="copyright">© {date.today().year} Diamond Ranch Farmstead</p>
</footer>
</body>
</html>
'''


def litter_page(plan):
    parents = {d["name"]: d for d in DATA.get("gampr_parents", [])}
    pair = []
    for role, key in (("Sire", "sire"), ("Dam", "dam")):
        dog = parents.get(plan[key], {"name": plan[key]})
        img = photo_or_mark(dog, dog["name"] + ", Armenian Gampr")
        link = url("/dogs/" + dog["slug"] + "/") if dog.get("slug") else ""
        cap = f'<strong>{esc(dog["name"])}</strong> {role}'
        if link:
            cap += f' · <a href="{link}">pedigree and health tests</a>'
        pair.append(f'<figure>{img}<figcaption>{cap}</figcaption></figure>')
    facts = []
    for label, key in (("Bred", "bred"), ("Due", "due"), ("Puppies go home", "go_home")):
        if plan.get(key):
            facts.append(f'<div><dt>{label}</dt><dd>{esc(plan[key])}</dd></div>')
    ups = sorted(plan.get("updates", []), key=lambda u: u["date"], reverse=True)
    items = []
    for u in ups:
        dt = date.fromisoformat(u["date"])
        nice = dt.strftime("%B %-d, %Y")
        photo_items = []
        for ph in u.get("photos", []):
            dims = ""
            if ph.get("width") and ph.get("height"):
                dims = f' width="{int(ph["width"])}" height="{int(ph["height"])}"'
            photo_items.append(f'<li><img src="{url("/assets/img/" + ph["photo"])}" alt="{esc(ph.get("alt",""))}" loading="lazy"{dims}></li>')
        photos = "".join(photo_items)
        photos = f'<ul class="gallery">{photos}</ul>' if photos else ""
        items.append(f'<li><time datetime="{u["date"]}">{nice}</time><h3>{esc(u["title"])}</h3>'
                     f'<p>{esc(u["text"])}</p>{photos}{render_videos(u.get("videos"))}</li>')
    title = f'{plan["sire"]} × {plan["dam"]} Litter'
    body = f"""
<nav class="crumbs" aria-label="Breadcrumb"><a href="{url('/gampr-puppies/')}">Gamprs</a> <span aria-hidden="true">/</span> {esc(title)}</nav>
<section class="page-head">
  <h1>{esc(plan["sire"])} × {esc(plan["dam"])} litter</h1>
  <p class="lede">Follow our next Armenian Gampr litter from breeding to go-home day. We add every milestone here as it happens.</p>
</section>
<section class="band">
  <div class="planned"><div class="planned-pair">{pair[0]}<span class="planned-x" aria-hidden="true">×</span>{pair[1]}</div>
  <div class="planned-text"><dl class="litter-facts">{"".join(facts)}</dl>
  <p>$3,200 with breeding rights, or $2,700 as a working guardian or companion without breeding rights. A $500 non-refundable deposit reserves a puppy once your application is approved. See our <a href="{url('/terms-conditions/')}">sales terms</a>.</p>
  <p class="hero-actions"><a class="button" href="{url('/gampr-puppies/')}#apply">Apply for a puppy</a></p></div></div>
</section>
<section class="band">
  <h2>Litter updates</h2>
  <ol class="litter-updates">{"".join(items)}</ol>
</section>
<section class="band">
  <h2>From this pairing before</h2>
  <p>Riley and Dozer's first litter was born December 18, 2025. <a href="{url('/dogs/riley/')}#litter">See videos and photos of those puppies on Riley's page</a>.</p>
</section>"""
    meta = {"title": f"{title}: Armenian Gampr Puppies Due January 2027 | Hereford AZ" if "January" in plan.get("due","") else f"{title} | Armenian Gampr Puppies",
            "description": f"Updates on our {plan['sire']} × {plan['dam']} Armenian Gampr litter in Hereford, Arizona, near Sierra Vista. Bred {plan.get('bred','')}, due {plan.get('due','')}. Join the waitlist.",
            "path": f"/litters/{plan['slug']}/", "section": "/gampr-puppies/"}
    return meta, body


REDIRECTS = {"/eggs/": "/chickens/"}


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "assets", OUT / "assets")
    pages = []
    for src in sorted((ROOT / "src" / "pages").glob("*.html")):
        meta, body = parse_page(src)
        meta["slug"] = src.stem
        page_html = layout(meta, fill(body))
        if meta["path"] == "/404/":
            target = OUT / "404.html"
        else:
            target = OUT / meta["path"].strip("/") / "index.html"
            if meta.get("sitemap", "yes") != "no":
                pages.append(meta["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html.replace('href=""', 'href="#"'))
    for dog in DATA.get("gampr_parents", []):
        meta, body = dog_page(dog)
        target = OUT / meta["path"].strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(meta, body))
        pages.append(meta["path"])
    for plan in DATA.get("planned_litters", []):
        if not plan.get("slug"):
            continue
        meta, body = litter_page(plan)
        target = OUT / meta["path"].strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(meta, body))
        pages.append(meta["path"])
    today = date.today().isoformat()
    sitemap = "".join(f"<url><loc>{SITE['url']}{p}</loc><lastmod>{today}</lastmod></url>" for p in pages)
    (OUT / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sitemap}</urlset>\n')
    robots = "User-agent: *\nDisallow: /\n" if SITE.get("preview") else \
        f"User-agent: *\nAllow: /\nSitemap: {SITE['url']}/sitemap.xml\n"
    (OUT / "robots.txt").write_text(robots)
    if not SITE.get("preview") and (ROOT / "CNAME").exists():
        shutil.copy(ROOT / "CNAME", OUT / "CNAME")
    for old, new in REDIRECTS.items():
        t = OUT / old.strip("/") / "index.html"
        t.parent.mkdir(parents=True, exist_ok=True)
        to = url(new)
        t.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
                     f'<title>Moved</title><link rel="canonical" href="{SITE["url"]}{new}">'
                     f'<meta http-equiv="refresh" content="0; url={to}"><meta name="robots" content="noindex"></head>'
                     f'<body><p>This page moved to <a href="{to}">{to}</a>.</p></body></html>')
    (OUT / ".nojekyll").write_text("")
    print(f"Built {len(pages) + 1} pages into {OUT} (base: '{BASE}')")


if __name__ == "__main__":
    main()
