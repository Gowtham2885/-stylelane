"""Low-stock notifications via an opt-in, dedicated Amazon SNS Standard topic."""
from contextlib import closing
import os
import re

THRESHOLD = 10
SCHEMA = """
CREATE TABLE IF NOT EXISTS stylelane_sms_outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    sku TEXT NOT NULL,
    stock INTEGER NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    message_id TEXT,
    error_code TEXT
);
CREATE TRIGGER IF NOT EXISTS stylelane_sms_new_low
AFTER INSERT ON products
WHEN NEW.quantity <= 10
BEGIN
    INSERT INTO stylelane_sms_outbox(product_id,product_name,sku,stock)
    VALUES(NEW.id,NEW.name,NEW.sku,NEW.quantity);
END;
CREATE TRIGGER IF NOT EXISTS stylelane_sms_cross_low
AFTER UPDATE OF quantity ON products
WHEN OLD.quantity > 10 AND NEW.quantity <= 10
BEGIN
    INSERT INTO stylelane_sms_outbox(product_id,product_name,sku,stock)
    VALUES(NEW.id,NEW.name,NEW.sku,NEW.quantity);
END;
CREATE TRIGGER IF NOT EXISTS stylelane_sms_recovered
AFTER UPDATE OF quantity ON products
WHEN OLD.quantity <= 10 AND NEW.quantity > 10
BEGIN
    UPDATE stylelane_sms_outbox SET state='skipped'
    WHERE product_id=NEW.id AND state='pending';
END;
CREATE TRIGGER IF NOT EXISTS stylelane_sms_removed
AFTER DELETE ON products
BEGIN
    UPDATE stylelane_sms_outbox SET state='skipped'
    WHERE product_id=OLD.id AND state='pending';
END;
"""

def settings():
    if os.environ.get("STYLELANE_SMS_ENABLED") != "1":
        return None
    arn = os.environ.get("STYLELANE_SMS_TOPIC_ARN", "").strip()
    match = re.fullmatch(r"arn:aws:sns:([a-z0-9-]+):\d{12}:([A-Za-z0-9_-]+)", arn)
    if not match:
        return None
    return arn, match.group(1)

def publish_sms(arn, region, message):
    import boto3
    from botocore.config import Config
    client = boto3.client("sns", region_name=region, config=Config(
        connect_timeout=3, read_timeout=4, retries={"total_max_attempts": 1}))
    attributes = {"AWS.SNS.SMS.SMSType":{"DataType":"String","StringValue":"Transactional"}}
    maximum = os.environ.get("STYLELANE_SMS_MAX_PRICE", "").strip()
    if maximum:
        attributes["AWS.SNS.SMS.MaxPrice"] = {"DataType":"Number","StringValue":maximum}
    for env, attr in (("STYLELANE_SMS_SENDER_ID","AWS.SNS.SMS.SenderID"),
                      ("STYLELANE_SMS_ENTITY_ID","AWS.MM.SMS.EntityId"),
                      ("STYLELANE_SMS_TEMPLATE_ID","AWS.MM.SMS.TemplateId")):
        value=os.environ.get(env,"").strip()
        if value:
            attributes[attr]={"DataType":"String","StringValue":value}
    result = client.publish(TopicArn=arn, Message=message, MessageAttributes=attributes)
    return result["MessageId"]

def clean(value, limit):
    # Keep the SMS short and avoid Unicode encoding surprises from product data.
    return re.sub(r"[^A-Za-z0-9 ._/-]", " ", str(value)).strip()[:limit]

def dispatch_one(app, get_db):
    config = settings()
    if not config:
        return "disabled or missing valid topic ARN"
    arn, region = config
    # Claim in a short SQLite transaction. Never call AWS while holding a DB lock.
    with closing(get_db()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        event = conn.execute("SELECT id,product_id FROM stylelane_sms_outbox WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
        if not event:
            return "no pending alerts"
        product = conn.execute("SELECT name,sku,quantity FROM products WHERE id=?", (event["product_id"],)).fetchone()
        if not product or product["quantity"] > THRESHOLD:
            conn.execute("UPDATE stylelane_sms_outbox SET state='skipped' WHERE id=?", (event["id"],))
            return "skipped recovered/deleted product"
        conn.execute("UPDATE stylelane_sms_outbox SET state='sending' WHERE id=?", (event["id"],))
    try:
        template=os.environ.get("STYLELANE_SMS_TEMPLATE","StyleLane low stock: {name} ({sku}) has {stock} units left. Please restock.")
        message=template.format(name=clean(product['name'],48),sku=clean(product['sku'],18),stock=product['quantity'])
        message_id = publish_sms(arn, region, message)
    except Exception as exc:
        # SNS may accept a publish even if its response is lost. Avoid blind retry.
        error_code = type(exc).__name__
        response = getattr(exc, 'response', None)
        if isinstance(response, dict):
            error_code = str(response.get('Error', {}).get('Code', error_code))
        with closing(get_db()) as conn, conn:
            conn.execute("UPDATE stylelane_sms_outbox SET state='failed',error_code=? WHERE id=?", (error_code[:100], event["id"]))
        app.logger.warning("StyleLane SMS event %s publish failed: %s", event["id"], error_code[:100])
        return "publish failed: " + error_code[:100]
    with closing(get_db()) as conn, conn:
        conn.execute("UPDATE stylelane_sms_outbox SET state='published',message_id=? WHERE id=?", (message_id,event["id"]))
    app.logger.info("StyleLane SMS event %s accepted by SNS", event["id"])
    return "published to SNS (delivery not confirmed)"

def install_sms(app, get_db):
    with closing(get_db()) as conn:
        conn.executescript(SCHEMA)

    @app.after_request
    def stylelane_sms_after_request(response):
        from flask import request
        if (request.method == "POST" and response.status_code < 400
                and request.endpoint in {"add_product","edit_product","place_order"}):
            try:
                dispatch_one(app,get_db)
            except Exception:
                # A notification issue must not break a completed inventory operation.
                app.logger.warning("StyleLane SMS queue could not be processed")
        return response

    @app.cli.command("sms-status")
    def sms_status():
        print("SNS configuration:", "enabled" if settings() else "disabled or incomplete")
        with closing(get_db()) as conn:
            for row in conn.execute("SELECT state,COUNT(*) AS total FROM stylelane_sms_outbox GROUP BY state"):
                print(row["state"], row["total"])
            for row in conn.execute("SELECT id,sku,stock,state,error_code FROM stylelane_sms_outbox ORDER BY id DESC LIMIT 10"):
                print(dict(row))
        print("'published' means SNS accepted the message, not confirmed phone delivery.")

    @app.cli.command("sms-send-pending")
    def sms_send_pending():
        print(dispatch_one(app,get_db))
