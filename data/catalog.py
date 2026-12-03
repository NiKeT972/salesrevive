"""Static reference lists for the synthetic Aqualine Industries dataset.

Everything here is invented: shop names, people, cities' assignment to dealers,
SKUs and schemes. Nothing describes a real company, person or product line.
"""
from __future__ import annotations

# ---------------------------------------------------------------- geography
# zone -> list of (city, state). Real Indian cities, made-up dealers.
ZONES: dict[str, list[tuple[str, str]]] = {
    "N": [("Delhi", "Delhi"), ("Jaipur", "Rajasthan"), ("Lucknow", "Uttar Pradesh"),
          ("Chandigarh", "Chandigarh"), ("Ludhiana", "Punjab"), ("Dehradun", "Uttarakhand"),
          ("Agra", "Uttar Pradesh"), ("Jodhpur", "Rajasthan"), ("Gurugram", "Haryana")],
    "S": [("Bengaluru", "Karnataka"), ("Chennai", "Tamil Nadu"), ("Hyderabad", "Telangana"),
          ("Kochi", "Kerala"), ("Coimbatore", "Tamil Nadu"), ("Vijayawada", "Andhra Pradesh"),
          ("Mysuru", "Karnataka"), ("Madurai", "Tamil Nadu"), ("Visakhapatnam", "Andhra Pradesh")],
    "E": [("Kolkata", "West Bengal"), ("Bhubaneswar", "Odisha"), ("Patna", "Bihar"),
          ("Ranchi", "Jharkhand"), ("Guwahati", "Assam"), ("Siliguri", "West Bengal"),
          ("Cuttack", "Odisha"), ("Jamshedpur", "Jharkhand")],
    "W": [("Mumbai", "Maharashtra"), ("Pune", "Maharashtra"), ("Ahmedabad", "Gujarat"),
          ("Surat", "Gujarat"), ("Nagpur", "Maharashtra"), ("Indore", "Madhya Pradesh"),
          ("Nashik", "Maharashtra"), ("Vadodara", "Gujarat"), ("Bhopal", "Madhya Pradesh")],
}
ZONE_NAMES = {"N": "North", "S": "South", "E": "East", "W": "West"}

# ---------------------------------------------------------------- names
SHOP_PREFIX = ["Shree", "Sai", "Om", "Jai", "New", "Royal", "Ganesh", "Balaji", "Laxmi", "Krishna",
               "Durga", "Mahalaxmi", "Vinayak", "Annapurna", "Siddhi", "Kaveri", "Ganga", "Narmada",
               "Trimurti", "Navdurga", "Sagar", "Surya", "Chamunda", "Ambika", "Shubham", "Prakash",
               "Modern", "National", "Unique", "Popular", "Star", "Classic", "Kamdhenu", "Tirupati"]
SHOP_SUFFIX = ["Sanitary Stores", "Hardware", "Pipe Centre", "Traders", "Agencies", "Enterprises",
               "Plumbing Mart", "Water Solutions", "Building Materials", "Sales Corporation",
               "Hardware & Sanitary", "Tank House", "Pipes & Fittings", "Distributors"]

FIRST_NAMES = ["Rakesh", "Suresh", "Anil", "Vijay", "Manoj", "Sanjay", "Ramesh", "Deepak", "Arvind",
               "Prakash", "Kiran", "Mahesh", "Rajiv", "Sunil", "Ajay", "Nitin", "Harish", "Gopal",
               "Pooja", "Kavita", "Sunita", "Meena", "Anita", "Rekha", "Lakshmi", "Divya", "Priya",
               "Imran", "Farhan", "Joseph", "Thomas", "Gurpreet", "Harpreet", "Venkat", "Srinivas",
               "Murali", "Bijoy", "Subhash", "Tapas", "Hemant"]
LAST_NAMES = ["Sharma", "Verma", "Patel", "Shah", "Reddy", "Nair", "Iyer", "Rao", "Gupta", "Agarwal",
              "Jain", "Mehta", "Desai", "Kulkarni", "Joshi", "Pillai", "Menon", "Das", "Ghosh", "Bose",
              "Singh", "Yadav", "Mishra", "Pandey", "Khan", "Fernandes", "Gill", "Naidu", "Patil", "Sinha"]

# ---------------------------------------------------------------- products
# category -> (sku templates, base price range in ₹, margin range)
CATEGORIES = ["tanks", "cpvc_pipes", "upvc_pipes", "fittings", "solvents"]
CATEGORY_LABEL = {"tanks": "Water Tanks", "cpvc_pipes": "CPVC Pipes", "upvc_pipes": "uPVC Pipes",
                  "fittings": "Fittings", "solvents": "Solvent Cements"}

PRODUCT_SPECS: dict[str, list[tuple[str, float]]] = {
    # (name, list price ₹)
    "tanks": [("Aqualine Triple-Layer Tank 500 L", 3900), ("Aqualine Triple-Layer Tank 750 L", 5600),
              ("Aqualine Triple-Layer Tank 1000 L", 7200), ("Aqualine Triple-Layer Tank 1500 L", 10400),
              ("Aqualine Triple-Layer Tank 2000 L", 13800), ("Aqualine Four-Layer Tank 1000 L", 8900),
              ("Aqualine Four-Layer Tank 2000 L", 16500), ("Aqualine Loft Tank 300 L", 2600),
              ("Aqualine Loft Tank 500 L", 3700), ("Aqualine Underground Tank 3000 L", 26500),
              ("Aqualine Underground Tank 5000 L", 41000), ("Aqualine Insulated Tank 1000 L", 11200)],
    "cpvc_pipes": [("Aqualine CPVC Pipe SDR11 1/2in 3m", 310), ("Aqualine CPVC Pipe SDR11 3/4in 3m", 520),
                   ("Aqualine CPVC Pipe SDR11 1in 3m", 840), ("Aqualine CPVC Pipe SDR13.5 1/2in 3m", 260),
                   ("Aqualine CPVC Pipe SDR13.5 3/4in 3m", 430), ("Aqualine CPVC Pipe SDR13.5 1in 3m", 700),
                   ("Aqualine CPVC Pipe SDR11 1.25in 3m", 1250), ("Aqualine CPVC Pipe SDR11 1.5in 3m", 1620),
                   ("Aqualine CPVC Pipe SDR11 2in 3m", 2580), ("Aqualine CPVC Pipe Sch80 1in 3m", 1180),
                   ("Aqualine CPVC Pipe Sch80 2in 3m", 3350), ("Aqualine CPVC Pipe SDR11 1/2in 5m", 505)],
    "upvc_pipes": [("Aqualine uPVC Pipe 1/2in 6m", 290), ("Aqualine uPVC Pipe 3/4in 6m", 410),
                   ("Aqualine uPVC Pipe 1in 6m", 620), ("Aqualine uPVC Pipe 1.5in 6m", 1150),
                   ("Aqualine uPVC Pipe 2in 6m", 1580), ("Aqualine SWR Pipe 75mm 3m", 640),
                   ("Aqualine SWR Pipe 110mm 3m", 980), ("Aqualine SWR Pipe 160mm 3m", 1960),
                   ("Aqualine Column Pipe 1.5in 3m", 1420), ("Aqualine Column Pipe 2in 3m", 1890),
                   ("Aqualine Agri Pipe 63mm 6m", 870), ("Aqualine Agri Pipe 90mm 6m", 1530)],
    "fittings": [("Aqualine CPVC Elbow 1/2in", 22), ("Aqualine CPVC Elbow 3/4in", 36),
                 ("Aqualine CPVC Tee 1/2in", 28), ("Aqualine CPVC Tee 3/4in", 46),
                 ("Aqualine CPVC Coupler 1/2in", 15), ("Aqualine Brass MTA 1/2in", 118),
                 ("Aqualine Ball Valve 1/2in", 265), ("Aqualine Ball Valve 1in", 520),
                 ("Aqualine SWR Bend 110mm", 165), ("Aqualine SWR Y-Tee 110mm", 290),
                 ("Aqualine uPVC Union 1in", 96), ("Aqualine Tank Connector 1in", 140),
                 ("Aqualine Fittings Assorted Box (100 pcs)", 2450), ("Aqualine SWR Fittings Assorted Box (50 pcs)", 2100)],
    "solvents": [("Aqualine CPVC Solvent 59 ml", 85), ("Aqualine CPVC Solvent 118 ml", 155),
                 ("Aqualine CPVC Solvent 237 ml", 290), ("Aqualine uPVC Solvent 100 ml", 95),
                 ("Aqualine uPVC Solvent 250 ml", 210), ("Aqualine uPVC Solvent 500 ml", 395),
                 ("Aqualine Thread Seal Tape (box of 50)", 450), ("Aqualine Primer 118 ml", 140),
                 ("Aqualine Heavy-Duty Solvent 500 ml", 520), ("Aqualine Solvent Combo Pack", 610)],
}
MARGIN_RANGE = {"tanks": (0.18, 0.26), "cpvc_pipes": (0.22, 0.30), "upvc_pipes": (0.16, 0.24),
                "fittings": (0.32, 0.45), "solvents": (0.38, 0.52)}

# ---------------------------------------------------------------- seasonality
# Month (1..12) multipliers per category. Tanks peak in summer (Mar–May); pipe and fitting work
# slows in the monsoon (Jul–Sep) and picks up for the festive/building season (Oct–Feb).
SEASONALITY: dict[str, list[float]] = {
    #            Jan   Feb   Mar   Apr   May   Jun   Jul   Aug   Sep   Oct   Nov   Dec
    "tanks":      [0.85, 0.95, 1.25, 1.40, 1.35, 1.00, 0.70, 0.70, 0.85, 1.05, 1.00, 0.90],
    "cpvc_pipes": [1.05, 1.05, 1.05, 1.00, 0.95, 0.90, 0.75, 0.75, 0.90, 1.20, 1.25, 1.10],
    "upvc_pipes": [1.05, 1.05, 1.10, 1.05, 0.95, 0.90, 0.75, 0.75, 0.90, 1.15, 1.20, 1.10],
    "fittings":   [1.05, 1.05, 1.05, 1.00, 0.95, 0.90, 0.80, 0.80, 0.90, 1.15, 1.20, 1.10],
    "solvents":   [1.00, 1.00, 1.05, 1.00, 0.95, 0.90, 0.80, 0.80, 0.90, 1.15, 1.20, 1.10],
}

# ---------------------------------------------------------------- tiers
TIERS = ["Platinum", "Gold", "Silver"]
TIER_SHARE = [0.10, 0.30, 0.60]
# median monthly purchase (₹), orders per month, credit limit (₹)
TIER_PROFILE = {
    "Platinum": {"monthly": 1_200_000, "orders": 9, "credit": 2_500_000},
    "Gold": {"monthly": 450_000, "orders": 6, "credit": 1_000_000},
    "Silver": {"monthly": 160_000, "orders": 3.5, "credit": 350_000},
}

# ---------------------------------------------------------------- injected problems
# cause -> share of all dealers. Seasonal dip is injected but is NOT a real problem.
PROBLEM_MIX = {
    "competitor_switch": 0.045,
    "credit_issue": 0.035,
    "lost_key_product": 0.035,
    "seasonal_dip": 0.045,
    "slow_decline": 0.045,
    "inactive": 0.045,
}

# ---------------------------------------------------------------- offers (approved schemes)
# Each tuple: code, name, type, eligible tiers, category ("any" = all), min order ₹, discount %,
# max discount ₹, description. Validity dates are set by the generator relative to the data window.
OFFERS = [
    ("MONSOON-TANK-8", "Monsoon Tank Saver", "discount", "Platinum,Gold,Silver", "tanks", 40_000, 8, 25_000,
     "8% off water tanks on orders above the minimum"),
    ("CPVC-VOL-6", "CPVC Volume Booster", "discount", "Platinum,Gold", "cpvc_pipes", 75_000, 6, 30_000,
     "6% off CPVC pipes on large orders"),
    ("UPVC-AGRI-5", "Agri Season uPVC Scheme", "discount", "Gold,Silver", "upvc_pipes", 30_000, 5, 12_000,
     "5% off uPVC and agri pipes"),
    ("FIT-COMBO-10", "Fittings Combo Pack Deal", "discount", "Platinum,Gold,Silver", "fittings", 15_000, 10, 8_000,
     "10% off fittings when bought with pipes"),
    ("SOLV-FREE-BOX", "Free Solvent Box", "free_goods", "Platinum,Gold,Silver", "solvents", 20_000, 4, 3_000,
     "One free solvent combo box per qualifying order"),
    ("PLAT-LOYAL-7", "Platinum Loyalty Bonus", "rebate", "Platinum", "any", 150_000, 7, 60_000,
     "7% quarter-end rebate for Platinum partners"),
    ("GOLD-COMEBACK-5", "Gold Partner Comeback", "discount", "Gold", "any", 60_000, 5, 20_000,
     "5% off the next order for returning Gold partners"),
    ("SILVER-STARTER-4", "Silver Restart Offer", "discount", "Silver", "any", 20_000, 4, 6_000,
     "4% off the next order for Silver partners"),
    ("CREDIT-EXT-30", "Extended Credit 30 Days", "credit_terms", "Platinum,Gold", "any", 50_000, 0, 0,
     "30 extra credit days on the next order (no price discount)"),
    ("TANK-INSTALL-FREE", "Free Tank Installation Kit", "free_goods", "Platinum,Gold,Silver", "tanks", 25_000, 3, 2_500,
     "Free connector and installation kit with tank orders"),
    ("FESTIVE-ALL-6", "Festive Season Scheme", "discount", "Platinum,Gold,Silver", "any", 35_000, 6, 18_000,
     "6% off all categories during the festive window"),
    ("CPVC-SWITCHBACK-9", "CPVC Switch-Back Offer", "discount", "Platinum,Gold,Silver", "cpvc_pipes", 25_000, 9, 15_000,
     "9% off CPVC pipes for partners rebuilding their CPVC range"),
    ("PIPE-BUNDLE-7", "Pipe + Fitting Bundle", "discount", "Platinum,Gold", "upvc_pipes", 50_000, 7, 20_000,
     "7% off uPVC pipe orders bundled with fittings"),
    ("SWR-PROJECT-5", "SWR Project Pricing", "discount", "Platinum,Gold,Silver", "upvc_pipes", 40_000, 5, 15_000,
     "5% project pricing on SWR drainage pipes"),
    ("EARLY-PAY-2", "Early Payment Cash Discount", "cash_discount", "Platinum,Gold,Silver", "any", 10_000, 2, 10_000,
     "2% cash discount when paid within 7 days"),
]
