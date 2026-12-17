"""Run from the StyleLane project with the Flask server stopped."""
from pathlib import Path
from datetime import datetime
import shutil
p=Path('stylelane_real_photos.py')
s=p.read_text(encoding='utf8')
if 'def fashion_terms(' in s: raise SystemExit('Already updated. Run refresh-stock-photos.')
start='        def sneaker_candidates():' if 'def sneaker_candidates():' in s else '        results=json.loads(get("https://api.unsplash.com/search/photos?'
end='            src=item["urls"]["small"]'
if s.count(start)!=1 or s.count(end)!=1 or 'def curated_key(name):' not in s:
    raise SystemExit('Different version. No files changed.')
logic=r'''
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

def curated_key(name):
    # Only reuse a built-in photo for a known description.
    terms=set(fashion_terms(name))
    for label in ("cotton t-shirt","white t-shirt","red cotton t-shirt","black t-shirt","black cotton t-shirt",
        "white oversized t-shirt","red t-shirt","blue jeans","blue denim jeans","blue slim fit jeans",
        "black cargo pants","black polo t-shirt","black polo","beige trench coat","sunglasses",
        "black sunglasses","black belt","black leather belt","floral summer dress","floral dress",
        "pink floral dress","olive green shirt","olive shirt","blue shirt","black travel backpack",
        "black backpack","brown leather handbag","brown handbag","black running shoes",
        "white sneakers","beige oversized hoodie","beige hoodie","denim jacket","blue denim jacket"):
        if terms==set(fashion_terms(label)):return _local_photo(label)
    return None

def _local_photo(name):
'''
# Precompute names once for large product lists.
logic=logic.replace('def curated_key(name):','def _known_photos():').replace('    terms=set(fashion_terms(name))','    photos={}').replace('        if terms==set(fashion_terms(label)):return _local_photo(label)\n    return None','        photos[frozenset(fashion_terms(label))]=label\n    return photos\n\n_KNOWN=_known_photos()\ndef curated_key(name):\n    label=_KNOWN.get(frozenset(fashion_terms(name)))\n    return _local_photo(label) if label else None')
patch='''        def fashion_candidates():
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
'''
s=(s[:s.index(start)]+patch+s[s.index(end,s.index(start)):]).replace('def curated_key(name):',logic)
compile(s,str(p),'exec')
backup=Path.cwd().parent/('stylelane_fashion_'+datetime.now().strftime('%Y%m%d%H%M%S%f')+'.bak')
shutil.copy2(p,backup)
tmp=p.with_suffix('.fashion.tmp')
tmp.write_text(s,encoding='utf8')
tmp.replace(p)
print('Fashion search installed. Backup:',backup)
