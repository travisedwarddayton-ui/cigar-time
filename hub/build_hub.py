"""Build derived `product_hub` table in duckdb/Cigar.duckdb.

Base = neptune_products (user decree). Enrichment joined per product_id:
attributes, prices (parsed from doc JSON), star histogram, CA reviews via
ca_product_match -> ratings. Lance stays read-only; hub is a derived DuckDB table.
"""
import duckdb, lance, pathlib

L = pathlib.Path("/mnt/projects/Deathstar-Lakehouse/lance/Cigar")

def tbl(name, columns=None):
    return lance.dataset(str(L / f"{name}.lance")).to_table(columns=columns)

products   = tbl("neptune_products", ["product_id", "name", "line_id", "description",
                                      "canonical_url", "image_url", "n_social_posts"])
index      = tbl("neptune_index", ["product_id", "line_name"])
attrs      = tbl("neptune_product_attributes")
prices     = tbl("neptune_product_prices")
stars      = tbl("neptune_product_ratings")
match      = tbl("ca_product_match", ["ca_id", "product_id", "score", "dist"])
ca         = tbl("ratings", ["ca_id", "name", "vitola", "score", "price_usd",
                             "tasting_note", "publication", "issue_date"])

con = duckdb.connect()  # in-memory; Cigar.duckdb is read-locked by lakehouse_ui
for n, t in [("products", products), ("idx", index), ("attrs", attrs),
             ("prices", prices), ("stars", stars), ("m", match), ("ca", ca)]:
    con.register(n, t)

hub = con.execute("""
WITH price_j AS (
  SELECT product_id,
         CAST(json_extract(doc, '$.NeptunePrices.NeptuneSinglePriceMin') AS DOUBLE) AS single_price_min,
         CAST(json_extract(doc, '$.NeptunePrices.NeptuneSinglePriceMax') AS DOUBLE) AS single_price_max,
         CAST(json_extract(doc, '$.NeptunePrices.NeptuneBoxPriceMin')    AS DOUBLE) AS box_price_min,
         CAST(json_extract(doc, '$.NeptunePrices.NeptuneBoxPriceMax')    AS DOUBLE) AS box_price_max
  FROM prices
),
ca_agg AS (
  SELECT m.product_id,
         count(*)                                        AS n_ca_reviews,
         round(avg(ca.score), 1)                         AS ca_score_avg,
         max(ca.score)                                   AS ca_score_max,
         arg_max(ca.tasting_note, ca.issue_date)         AS ca_tasting_note,
         arg_max(ca.vitola, ca.issue_date)               AS ca_vitola,
         arg_max(ca.issue_date, ca.issue_date)           AS ca_latest_issue
  FROM m JOIN ca USING (ca_id)
  GROUP BY m.product_id
)
SELECT p.product_id, p.name, p.line_id, i.line_name,
       a.manufacturer, a.origin, a.wrapper, a.wrapper_color, a.binder, a.filler,
       a.shape, a.strength, a.length, a.ring_gauge, a.rolling_type,
       pj.single_price_min, pj.single_price_max, pj.box_price_min, pj.box_price_max,
       s.average_rating AS star_avg, s.rating_count AS star_count,
       p.n_social_posts,
       c.n_ca_reviews, c.ca_score_avg, c.ca_score_max,
       c.ca_tasting_note, c.ca_vitola, c.ca_latest_issue,
       p.description, p.canonical_url, p.image_url
FROM products p
LEFT JOIN idx     i  USING (product_id)
LEFT JOIN attrs   a  USING (product_id)
LEFT JOIN price_j pj USING (product_id)
LEFT JOIN stars   s  USING (product_id)
LEFT JOIN ca_agg  c  USING (product_id)
""").fetch_arrow_table()

import lancedb
ldb = lancedb.connect("/mnt/projects/Deathstar-Lakehouse/lance/Cigar")
ldb.create_table("product_hub", hub, mode="overwrite")  # derived, regeneratable from base tables
con.register("product_hub", hub)

n = con.sql("SELECT count(*) FROM product_hub").fetchone()[0]
cov = con.sql("""SELECT
    count(*) FILTER (n_ca_reviews IS NOT NULL)                  AS with_ca,
    count(*) FILTER (n_social_posts > 0)                        AS with_social,
    count(*) FILTER (single_price_min IS NOT NULL)              AS with_price,
    count(*) FILTER (star_count > 0)                            AS with_stars,
    count(*) FILTER (wrapper IS NOT NULL AND wrapper <> '')     AS with_blend
  FROM product_hub""").fetchone()
print(f"product_hub rows={n}")
print(f"coverage: CA={cov[0]}  social={cov[1]}  price={cov[2]}  stars={cov[3]}  blend={cov[4]}")

print("\n=== sample enriched card (rich CA + social) ===")
row = con.sql("""SELECT * EXCLUDE (description, canonical_url, image_url)
  FROM product_hub
  WHERE n_ca_reviews >= 3 AND n_social_posts >= 50 AND single_price_min IS NOT NULL
  ORDER BY n_social_posts DESC LIMIT 1""").fetchdf()
print(row.T.to_string())
con.close()
