"""Each company's GICS sector and industry, for the industry sections and checks.
Order of trust: the live S&P 500 list (sp/dl/sp500.html), then sp/gics_fallback.json, then the last Companies list."""
import json, os, re, html
HERE = os.path.dirname(os.path.abspath(__file__))

def industries():
    out = {}
    p = os.path.join(HERE, "..", "out", "companies.json")
    if os.path.exists(p):
        for t, v in json.load(open(p)).get("companies", {}).items():
            out[t] = (v[0], v[1])
    fb = os.path.join(HERE, "gics_fallback.json")
    if os.path.exists(fb):
        for t, v in json.load(open(fb)).items():
            out[t] = (v[0], v[1])
    lp = os.path.join(HERE, "dl", "sp500.html")
    if os.path.exists(lp):
        s = open(lp, encoding="utf-8").read()
        m = re.search(r'<table[^>]*id="constituents".*?</table>', s, re.S)
        cell = lambda c: html.unescape(re.sub(r"<[^>]+>", "", c)).strip()
        if m:
            for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S)[1:]:
                r = [cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
                if len(r) >= 4:
                    out[r[0]] = (r[2], r[3])
    return out

# industry groups with their own Analyzer section, metric cards and checks (by GICS industry, or sector for utilities)
GROUPS = {
    "hmo": {"Managed Health Care"},
    "aero": {"Aerospace & Defense"},
    "soft": {"Application Software", "Systems Software", "Internet Services & Infrastructure", "Interactive Media & Services",
             "Interactive Home Entertainment"},
    "oilgas": {"Oil & Gas Exploration & Production", "Integrated Oil & Gas"},
    "freight": {"Rail Transportation", "Cargo Ground Transportation", "Air Freight & Logistics"},
    "semi": {"Semiconductors", "Semiconductor Materials & Equipment"},
    "pharma": {"Pharmaceuticals", "Biotechnology"},
    "telecom": {"Integrated Telecommunication Services", "Wireless Telecommunication Services", "Cable & Satellite"},
    "airline": {"Passenger Airlines"},
    # groups that only get filing-text checks
    "retail": {"Broadline Retail", "Consumer Staples Merchandise Retail", "Apparel Retail", "Home Improvement Retail",
               "Computer & Electronics Retail", "Automotive Retail", "Other Specialty Retail", "Homefurnishing Retail",
               "Food Retail", "Drug Retail"},
    "restaurant": {"Restaurants"},
    "homebuild": {"Homebuilding"},
    "hotel": {"Hotels, Resorts & Cruise Lines", "Casinos & Gaming"},
    "hw": {"Technology Hardware, Storage & Peripherals", "Communications Equipment", "Electronic Components",
           "Electronic Equipment & Instruments", "Electronic Manufacturing Services", "Technology Distributors"},
    "machinery": {"Industrial Machinery & Supplies & Components", "Construction Machinery & Heavy Transportation Equipment",
                  "Agricultural & Farm Machinery", "Electrical Components & Equipment", "Heavy Electrical Equipment",
                  "Industrial Conglomerates", "Building Products"},
    "life": {"Life & Health Insurance"},
    "assetmgr": {"Asset Management & Custody Banks"},
    "inbroker": {"Insurance Brokers"},
}

def group(sector, industry):
    if sector == "Utilities":
        return "util"
    return next((g for g, s in GROUPS.items() if industry in s), None)
