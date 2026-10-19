import pymongo

uri = (
    "mongodb://admin:sGwaiRdoaYtBiaqq4n9qaRkr@103.127.146.57:30017/"
    "?authSource=admin&directConnection=true"
)
c = pymongo.MongoClient(uri, serverSelectionTimeoutMS=20000)
print("ping", c.admin.command("ping"))
demo = "f969745c-f492-4b86-88ed-6588e9f28bb3"
src = "94b6063f-4be8-485d-aa0e-3c5992d80a72"
td = c["trade"]["trade_details"]
print("src", td.count_documents({"portfolioId": src}))
td.delete_many({"portfolioId": demo})
batch = []
n = 0
for row in td.find({"portfolioId": src}).limit(200):
    row = dict(row)
    old = row["_id"]
    row["_id"] = f"demo-{old}"
    row["portfolioId"] = demo
    if "userId" in row:
        row["userId"] = "demo-system"
    batch.append(row)
    n += 1
    if len(batch) >= 50:
        td.insert_many(batch, ordered=False)
        batch = []
if batch:
    td.insert_many(batch, ordered=False)
print("seeded", n, "after", td.count_documents({"portfolioId": demo}))
p = c["portfolio"]["portfolios"].find_one({"_id": demo})
eq = p.get("equities") or []
print("portfolio equities", len(eq), "symbol0", (eq[0].get("symbol") if eq else None))
r = c["portfolio"]["portfolio_holdings_cache"].delete_many({"_id": {"$regex": demo}})
print("cache cleared", r.deleted_count)
