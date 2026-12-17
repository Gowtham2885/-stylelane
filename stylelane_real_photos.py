"""Real stock-photo catalog and optional Pexels API selection for StyleLane.
Images are representative examples, not proof of an exact SKU or actual inventory.
"""
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen
import hashlib
import io
import json
import os
import re
import tempfile

COLORS=set("black white blue navy brown tan beige cream green olive red pink purple yellow orange gray silver gold maroon burgundy teal khaki".split())
STYLE_WORDS=set("denim leather cargo polo running trench floral printed striped checked oversized slim formal casual cotton".split())
STOP=set("a an the men mens women womens for of and new premium classic everyday fashion style regular fit casual product".split())

def norm(s):
    s=re.sub(r"[^a-z0-9]+"," ",str(s).lower())
    s=re.sub(r"\bt shirt\b|\btee\b|\btees\b|\btshirts\b","tshirt",s)
    s=re.sub(r"\bgrey\b","gray",s)
    s=re.sub(r"\bhoodies\b","hoodie",s)
    s=re.sub(r"\bsneaker\b","sneakers",s)
    s=re.sub(r"\bjean\b","jeans",s)
    return " ".join(s.split())


_FASHION_GROUPS="""dress dresses
gown gowns
saree sari saris sarees
kurta kurtas
kurti kurtis
lehenga lehengas
sundress sundresses
jumpsuit jumpsuits
skirt skirts
blouse blouses
top tops
shirt shirts
tshirt tshirts
jacket jackets
coat coats
blazer blazers
hoodie hoodies
sweater sweaters jumper jumpers
cardigan cardigans
sweatshirt sweatshirts
trousers pants trouser pant
sneakers trainers plimsolls
shoes shoe
sandal sandals
boot boots
heel heels
loafer loafers
bag bags
handbag handbags purse purses
backpack backpacks rucksack rucksacks
clutch clutches
wallet wallets
belt belts
watch watches wristwatch wristwatches
smartwatch smartwatches
sunglasses shades
earring earrings
necklace necklaces
pendant pendants
ring rings
bracelet bracelets
bangle bangles
anklet anklets
scarf scarves scarfs
hat hats
cap caps
tie ties
glove gloves
sock socks
hairclip hairclips
headband headbands
jewelry jewellery
floral flowered
striped stripes
checked checkered
gold golden
tote totes"""
_GROUPS=[line.split() for line in _FASHION_GROUPS.splitlines()]
_WORD={w:g[0] for g in _GROUPS for w in g}
_OTHER={g[0]:g[1] for g in _GROUPS}
_HUES=COLORS|set("lime mint lavender mustard peach coral turquoise ivory champagne indigo violet magenta cyan mauve lilac rust burgundy charcoal".split())
def fashion_terms(text):
    text=norm(text)
    for pattern,word in [(r"hand bags?","handbag"),(r"sun glasses","sunglasses"),(r"wrist watches|wrist watch","watch"),(r"ear rings?","earring"),(r"hair clips?","hairclip"),(r"canvas (shoes?|trainers|plimsolls)","canvas sneakers"),(r"maxidress","maxi dress"),(r"mini dress|minidress","mini dress"),(r"polka dots?","polkadot"),(r"flower print|floral print","floral"),(r"women s|men s","")]:
        text=re.sub(r"\b(?:"+pattern+r")\b",word,text)
    return [_WORD.get(w,w) for w in text.split() if w not in STOP]

def fashion_match(name,caption):
    required=set(fashion_terms(name))
    if not required-_HUES:return False
    for part in re.split(r'[.!?;\n]',caption):
        tokens=fashion_terms(part)
        for i in range(len(tokens)):
            window=set(tokens[i:i+len(required)+4])
            if required<=window:
                if required&_HUES and (window&_HUES)-required:continue
                if "dress" in required and "dress shoes" in " ".join(tokens[i:i+len(required)+4]):continue
                return True
    return False

def fashion_queries(name):
    terms=fashion_terms(name)
    alternative=" ".join(_OTHER.get(w,w) for w in terms)
    if "canvas" in terms and "sneakers" in terms:
        alternative=" ".join(terms).replace("sneakers","shoes")
    primary=" ".join(terms).replace("tshirt","t-shirt")
    return list(dict.fromkeys(q for q in [name.strip().lower(),alternative,primary,primary+" fashion"] if q))[:3]

def _known_photos():
    # Only reuse a built-in photo for a known description.
    photos={}
    for label in ("cotton t-shirt","white t-shirt","red cotton t-shirt","black t-shirt","black cotton t-shirt",
        "white oversized t-shirt","red t-shirt","blue jeans","blue denim jeans","blue slim fit jeans",
        "black cargo pants","black polo t-shirt","black polo","beige trench coat","sunglasses",
        "black sunglasses","black belt","black leather belt","floral summer dress","floral dress",
        "pink floral dress","olive green shirt","olive shirt","blue shirt","black travel backpack",
        "black backpack","brown leather handbag","brown handbag","black running shoes",
        "white sneakers","beige oversized hoodie","beige hoodie","denim jacket","blue denim jacket"):
        photos[frozenset(fashion_terms(label))]=label
    return photos

_KNOWN=_known_photos()
def curated_key(name):
    label=_KNOWN.get(frozenset(fashion_terms(name)))
    return _local_photo(label) if label else None

def _local_photo(name):

    s=norm(name); w=set(s.split()); c=w & COLORS
    def has(*terms): return all(t in w for t in terms)
    def color(*allowed): return not c or c <= set(allowed)
    # Unsupported pattern/style is never silently substituted.
    if w & {"printed","graphic","striped","checked","plaid","embellished"}: return None
    if has("denim","jacket") and color("blue"): return "denim-jacket"
    if has("trench","coat") and color("beige"): return "beige-trench"
    if "hoodie" in w and color("beige") and "beige" in c: return "beige-hoodie"
    if "running" in w and ("shoes" in w or "sneakers" in w) and color("black") and "black" in c: return "black-running-shoes"
    if "sneakers" in w and color("white") and "white" in c and "running" not in w: return "white-sneakers"
    if has("floral","dress") and color("pink"): return "floral-dress"
    if has("cargo","pants") and color("black") and "black" in c: return "black-cargo"
    if "jeans" in w and color("blue") and "cargo" not in w: return "blue-jeans"
    if "backpack" in w and color("black") and "black" in c: return "black-backpack"
    if ("handbag" in w or "purse" in w) and color("brown") and "brown" in c: return "brown-handbag"
    if "belt" in w and c=={"black"}: return "black-belt"
    if "belt" in w and c=={"brown"}: return "brown-belt"
    if "sunglasses" in w and color("black"): return "sunglasses"
    if "polo" in w and c=={"black"}: return "black-polo"
    if "tshirt" in w and "polo" not in w:
        if "oversized" in w: return "white-oversized-tshirt" if c=={"white"} else None
        if c=={"black"}:return "black-tshirt"
        if c=={"red"}:return "red-tshirt"
        if color("white"):return "white-tshirt"
    if "shirt" in w and not w & {"tshirt","polo","denim","floral","silk","leather"}:
        if c and c<={"olive","green"} and "olive" in c:return "olive-shirt"
        if c=={"blue"}:return "blue-shirt"
    return None

def cache_id(name):
    return hashlib.sha256(norm(name).encode()).hexdigest()

def alt_matches(name, alt):
    words=set(norm(name).split())
    description=set(norm(alt).split())
    needed=(words-STOP)
    # Require named colors and meaningful garment/style words in provider's caption.
    return bool(needed) and needed <= description

def read_json(path):
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):return None

def fetch_bytes(url, headers, allowed_host, limit, timeout=8):
    if urlparse(url).scheme!="https" or urlparse(url).hostname!=allowed_host:
        raise ValueError("Unexpected photo provider host")
    with urlopen(Request(url,headers=headers),timeout=timeout) as r:
        if urlparse(r.geturl()).hostname!=allowed_host:raise ValueError("Unexpected redirect")
        data=r.read(limit+1)
    if len(data)>limit:raise ValueError("Photo response exceeds size limit")
    return data

def install_real_photos(app,get_db):
    static=Path(app.static_folder)
    catalog=static/"images"/"real-samples"
    cache=static/"images"/"photo-search"
    sources=read_json(catalog/"sources.json") or {}
    def resolve(name):
        key=curated_key(name)
        if key in sources and (catalog/(key+".webp")).is_file():
            return {"file":"images/real-samples/"+key+".webp","credit":sources[key]["credit"]}
        digest=cache_id(name); meta=read_json(cache/(digest+".json"))
        if meta and (cache/(digest+".webp")).is_file():
            return {"file":"images/photo-search/"+digest+".webp","credit":meta.get("credit","Pexels")}
        record=read_json(Path(app.instance_path)/"unsplash"/(digest+".json"))
        if record and record.get("remote","").startswith("https://images.unsplash.com/") and record.get("profile","").startswith("https://unsplash.com/"):
            return record
        return None
    def unsplash(name, token):
        headers={"Authorization":"Client-ID "+token,"Accept-Version":"v1"}
        def get(url):
            return fetch_bytes(url,headers,"api.unsplash.com",2000000,timeout=15)
        def fashion_candidates():
            seen=set()
            for query in fashion_queries(name):
                results=json.loads(get("https://api.unsplash.com/search/photos?"+urlencode(
                    {"query":query,"per_page":30,"content_filter":"high"})))
                for item in results.get("results",[]):
                    if item.get("id") and item["id"] in seen:continue
                    seen.add(item.get("id"))
                    if item.get("premium") or item.get("plus"):continue
                    if any(fashion_match(name,item.get(field) or "") for field in ("alt_description","description")):
                        yield item
        for item in fashion_candidates():
            src=item["urls"]["small"]
            if not src.startswith("https://images.unsplash.com/"):continue
            user=item["user"]
            profile=user["links"]["html"].split("?")[0]
            if not profile.startswith("https://unsplash.com/"):continue
            record={"remote":src,"credit":user["name"],
                    "profile":profile+"?utm_source=stylelane&utm_medium=referral"}
            get(item["links"]["download_location"])
            folder=Path(app.instance_path)/"unsplash"
            folder.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=folder,mode="w",delete=False) as f:
                json.dump(record,f)
            Path(f.name).replace(folder/(cache_id(name)+".json"))
            return "Unsplash photo selected"
        return "No close Unsplash match"
    app.jinja_env.globals["stylelane_real_photo"]=resolve
    def search(name):
        if resolve(name): return "already matched"
        key=os.environ.get("STYLELANE_UNSPLASH_KEY","").strip()
        if key:return unsplash(name,key)
        token=os.environ.get("STYLELANE_PEXELS_API_KEY","").strip()
        if not token:return "photo search not configured"
        query=norm(name)
        if not query:return "empty product name"
        url="https://api.pexels.com/v1/search?"+urlencode({"query":query+" product fashion","per_page":12})
        result=json.loads(fetch_bytes(url,{"Authorization":token},"api.pexels.com",2_000_000))
        for photo in result.get("photos",[]):
            if not alt_matches(name,photo.get("alt","")):continue
            try:
                from PIL import Image, ImageOps
                data=fetch_bytes(photo["src"]["medium"],{"User-Agent":"StyleLane catalog"},"images.pexels.com",5_000_000)
                im=Image.open(io.BytesIO(data))
                if im.width*im.height>16_000_000:continue
                im=ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((850,850))
                cache.mkdir(parents=True,exist_ok=True)
                key=cache_id(name)
                with tempfile.NamedTemporaryFile(dir=cache,suffix=".webp",delete=False) as tmp: temp=Path(tmp.name)
                try:
                    im.save(temp,format="WEBP",quality=85)
                    temp.replace(cache/(key+".webp"))
                finally:temp.unlink(missing_ok=True)
                meta={"credit":str(photo.get("photographer","Pexels"))+" / Pexels","source":str(photo.get("url",""))}
                (cache/(key+".json")).write_text(json.dumps(meta),encoding="utf-8")
                return "selected representative stock photo"
            except (ValueError, OSError, KeyError):continue
        return "no sufficiently matching stock photo"
    @app.after_request
    def auto_photo(response):
        from flask import request
        if (not (os.environ.get("STYLELANE_PEXELS_API_KEY") or os.environ.get("STYLELANE_UNSPLASH_KEY")) or request.method!="POST"
            or request.endpoint not in {"add_product","edit_product"} or response.status_code not in {302,303}):
            return response
        try:
            sku=request.form.get("sku","").strip(); name=request.form.get("name","").strip()
            with closing(get_db()) as conn:
                product=conn.execute("SELECT name,image FROM products WHERE sku=?",(sku,)).fetchone()
            if product and product["name"]==name and not product["image"]:search(name)
        except Exception:
            app.logger.warning("Optional StyleLane stock-photo search failed; product saved normally")
        return response
    @app.cli.command("refresh-stock-photos")
    def refresh_stock_photos():
        if not (os.environ.get("STYLELANE_PEXELS_API_KEY") or os.environ.get("STYLELANE_UNSPLASH_KEY")):
            print("Set STYLELANE_UNSPLASH_KEY first.");return
        with closing(get_db()) as conn:
            products=conn.execute("SELECT name FROM products WHERE image IS NULL OR image=''").fetchall()
        for product in products:
            try: print(product["name"]+": "+search(product["name"]))
            except Exception as e:print(product["name"]+": search failed ("+type(e).__name__+")")
