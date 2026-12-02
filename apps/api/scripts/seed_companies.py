"""Seed the company watchlist (~100 tiered companies, doc section 9).

Run: cd apps/api && PYTHONPATH=. uv run --project ../.. python -m scripts.seed_companies
The first discovery run auto-probes each for its ATS (greenhouse/lever/ashby/workday).
"""
import asyncio
import re
import sys

from app.database.models.jobs import Company
from app.db.session import dispose_engine, get_session_factory
from sqlalchemy import select

# tier: mnc | startup
WATCHLIST = [
    # --- MNCs (user-named + top tier) ---
    ("American Express", "mnc"), ("ZS Associates", "mnc"), ("Concentrix", "mnc"),
    ("NVIDIA", "mnc"), ("Apple", "mnc"), ("Oracle", "mnc"), ("Microsoft", "mnc"),
    ("Google", "mnc"), ("Amazon", "mnc"), ("Adobe", "mnc"), ("Salesforce", "mnc"),
    ("IBM", "mnc"), ("Intel", "mnc"), ("Qualcomm", "mnc"), ("Samsung R&D", "mnc"),
    ("Cisco", "mnc"), ("ServiceNow", "mnc"), ("Uber", "mnc"), ("Netflix", "mnc"),
    ("Databricks", "mnc"), ("Stripe", "mnc"), ("Airbnb", "mnc"), ("Walmart Global Tech", "mnc"),
    ("Goldman Sachs", "mnc"), ("JPMorgan Chase", "mnc"), ("Mastercard", "mnc"),
    ("Visa", "mnc"), ("Target", "mnc"), ("Walmart", "mnc"), ("Bank of America", "mnc"),
    ("Deloitte", "mnc"), ("EY", "mnc"), ("KPMG", "mnc"), ("PwC", "mnc"),
    ("Accenture", "mnc"), ("Capgemini", "mnc"), ("Cognizant", "mnc"), ("Infosys", "mnc"),
    ("TCS", "mnc"), ("Wipro", "mnc"), ("HCLTech", "mnc"), ("Tech Mahindra", "mnc"),
    ("LTIMindtree", "mnc"), ("Mphasis", "mnc"), ("Persistent Systems", "mnc"),
    ("Publicis Sapient", "mnc"), ("Thoughtworks", "mnc"), ("Nagarro", "mnc"),
    ("EPAM Systems", "mnc"), ("Globant", "mnc"),
    # --- GCC / product MNCs in India ---
    ("Walmart Labs", "mnc"), ("Flipkart", "startup"), ("Myntra", "startup"),
    ("PhonePe", "startup"), ("Paytm", "startup"), ("Swiggy", "startup"), ("Zomato", "startup"),
    ("Razorpay", "startup"), ("CRED", "startup"), ("Zeta", "startup"), ("Meesho", "startup"),
    ("Zepto", "startup"), ("Groww", "startup"), ("Dream11", "startup"), ("Lenskart", "startup"),
    ("Urban Company", "startup"), ("Nykaa", "startup"), ("PolicyBazaar", "startup"),
    ("Cars24", "startup"), ("Spinny", "startup"), ("Ola", "startup"), ("Ola Electric", "startup"),
    ("Zerodha", "startup"), ("Upstox", "startup"), ("Angel One", "startup"), ("Groww Credit", "startup"),
    ("CoinDCX", "startup"), ("CoinSwitch", "startup"), ("Slice", "startup"), ("Jupiter", "startup"),
    ("Fi Money", "startup"), ("BharatPe", "startup"), ("Simpl", "startup"), ("ZestMoney", "startup"),
    ("Perfios", "startup"), ("Yubi", "startup"), ("Kissht", "startup"),
    # --- AI-native / well-funded startups (global remote-friendly) ---
    ("Notion", "startup"), ("Ramp", "startup"), ("Glean", "startup"), ("Sierra", "startup"),
    ("Together AI", "startup"), ("Perplexity", "startup"), ("Scale AI", "startup"),
    ("Anthropic", "startup"), ("OpenAI", "startup"), ("Cohere", "startup"), ("Mistral AI", "startup"),
    ("Hugging Face", "startup"), ("Weights & Biases", "startup"), ("Lambda Labs", "startup"),
    ("Grammarly", "startup"), ("Canva", "startup"), ("Figma", "startup"), ("Atlassian", "mnc"),
    ("Asana", "startup"), ("Dropbox", "startup"), ("Twilio", "mnc"), ("Okta", "mnc"),
    ("Snowflake", "mnc"), ("Palantir", "mnc"), ("Airtable", "startup"), ("Linear", "startup"),
    ("Vercel", "startup"), ("Supabase", "startup"), ("Neon", "startup"),
    # --- India AI/SaaS startups ---
    ("Freshworks", "startup"), ("Zoho", "startup"), ("Postman", "startup"), ("BrowserStack", "startup"),
    ("Chargebee", "startup"), ("Innovaccer", "startup"), ("Whatfix", "startup"), ("MoEngage", "startup"),
    ("Clevertap", "startup"), ("Netcore", "startup"), (" LeadSquared", "startup"), ("Mindtickle", "startup"),
    ("Observe.AI", "startup"), ("Uniphore", "startup"), ("Yellow.ai", "startup"), ("Haptik", "startup"),
    ("Gupshup", "startup"), ("Zensa", "startup"), ("Sarvam AI", "startup"), ("Krutrim", "startup"),
    ("Fractal Analytics", "startup"), ("Tiger Analytics", "startup"), ("Mu Sigma", "startup"),
    ("Gramener", "startup"), ("Quantiphi", "startup"), ("Arya.ai", "startup"), ("Mad Street Den", "startup"),
]


# --- Small companies / startups across all India metros (user: "definitely want to target those") ---
SMALL_COMPANIES = [
    # Delhi NCR (Gurgaon/Delhi/Noida)
    ("Zomato", "startup"), ("BharatPe", "startup"), ("Zopper", "startup"), ("Wingify", "startup"),
    ("Info Edge", "startup"), ("PolicyX", "startup"), ("LexStart", "startup"), ("Sila", "startup"),
    ("Classplus", "startup"), ("Lead School", "startup"), ("Physics Wallah", "startup"), ("upGrad", "startup"),
    ("Scaler", "startup"), ("InterviewBit", "startup"), ("Sokrati", "startup"), ("Netmeds", "startup"),
    ("1mg", "startup"), ("PharmEasy", "startup"), ("Practo", "startup"), ("CityMall", "startup"),
    ("DealShare", "startup"), ("Bijak", "startup"), ("ElasticRun", "startup"), ("Shiprocket", "startup"),
    ("Vahan", "startup"), ("Apna", "startup"), ("Cutshort", "startup"), ("Instahyre", "startup"),
    ("Angel One", "startup"), ("Scripbox", "startup"), ("Kuvera", "startup"), ("INDmoney", "startup"),
    ("Jiraaf", "startup"), ("GoldenPi", "startup"), ("WintWealth", "startup"), ("Aspora", "startup"),
    ("Juspay", "startup"), ("HyperVerge", "startup"), ("Signzy", "startup"), ("Setu", "startup"),
    ("Kissht", "startup"), ("Simpl", "startup"), ("Zest", "startup"), ("Yubi", "startup"),
    ("Perfios", "startup"), ("Cloudsek", "startup"), ("CoreStack", "startup"), ("Facilio", "startup"),
    ("Kissflow", "startup"), ("Freshworks", "startup"), ("Zoho", "startup"), ("Postman", "startup"),
    ("BrowserStack", "startup"), ("Innovaccer", "startup"), ("Chargebee", "startup"), ("Whatfix", "startup"),
    ("MoEngage", "startup"), ("CleverTap", "startup"), ("Netcore", "startup"), ("Mindtickle", "startup"),
    ("Observe.AI", "startup"), ("Uniphore", "startup"), ("Yellow.ai", "startup"), ("Haptik", "startup"),
    ("Gupshup", "startup"), ("Sarvam AI", "startup"), ("Krutrim", "startup"), ("Quantiphi", "startup"),
    ("Fractal Analytics", "startup"), ("Tiger Analytics", "startup"), ("Gramener", "startup"),
    ("Tredence", "startup"), ("TheMathCompany", "startup"), ("Latentview", "startup"), ("M2P Fintech", "startup"),
    ("Zeta", "startup"), ("Amagi", "startup"), ("Sirion", "startup"), ("Icertis", "startup"),
    ("Ushur", "startup"), ("Wati", "startup"), ("Rocketium", "startup"), ("Airtribe", "startup"),
    ("Nagarro", "startup"), ("EPAM", "mnc"), ("Globant", "mnc"), ("Thoughtworks", "mnc"),
    # Bangalore
    ("Swiggy", "startup"), ("Razorpay", "startup"), ("CRED", "startup"), ("Meesho", "startup"),
    ("Zepto", "startup"), ("Groww", "startup"), ("Dream11", "startup"), ("Lenskart", "startup"),
    ("Urban Company", "startup"), ("Nykaa", "startup"), ("Cars24", "startup"), ("Spinny", "startup"),
    ("Upstox", "startup"), ("Zerodha", "startup"), ("Rippling", "startup"), ("Deel", "startup"),
    ("Darwinbox", "startup"), ("Hasura", "startup"), ("Airbase", "startup"), ("Dataweave", "startup"),
    ("Fynd", "startup"), ("Gofynd", "startup"), ("Wishlink", "startup"), ("Mensa Brands", "startup"),
    ("Wakefit", "startup"), ("boAt", "startup"), ("Noise", "startup"), ("Honasa", "startup"),
    ("Zetwerk", "startup"), ("OfBusiness", "startup"), ("Moglix", "startup"), ("Rapido", "startup"),
    ("Porter", "startup"), ("Dunzo", "startup"), ("Flipkart", "startup"), ("Myntra", "startup"),
    ("PhonePe", "startup"), ("Paytm", "startup"), ("Paytm Money", "startup"),
    # Hyderabad / Pune / Mumbai / Chennai
    ("Salesforce India", "mnc"), ("Virtusa", "mnc"), ("Zenoti", "startup"), ("Zensar", "startup"),
    ("FirstCry", "startup"), ("Brainvire", "startup"), ("Mindbowser", "startup"), ("Simform", "startup"),
    ("Zeus Systems", "startup"), ("Zenayer", "startup"), ("Jungleworks", "startup"), ("Ksolves", "startup"),
]


def norm(name: str) -> str:
    return re.sub(r"\s+", " ", name.lower().strip())


async def seed() -> None:
    factory = get_session_factory()
    async with factory() as db:
        existing = {c.name for c in (await db.execute(select(Company))).scalars().all()}
        added = 0
        for source in (WATCHLIST, SMALL_COMPANIES):
            for name, tier in source:
                clean = name.strip()
                if clean in existing:
                    continue
                db.add(Company(name=clean, normalized_name=norm(clean), tier=tier, aliases=[]))
                added += 1
        await db.commit()
        total = len((await db.execute(select(Company))).scalars().all())
        print(f"watchlist: added {added}, total {total} companies")
    await dispose_engine()


if __name__ == "__main__":
    sys.exit(asyncio.run(seed()))
