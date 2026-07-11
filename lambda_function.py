import boto3
import json
import email
from email import policy
from datetime import datetime

s3 = boto3.client("s3")

bedrock = boto3.client(
    "bedrock-runtime",
    region_name="us-east-1"
)

OUTPUT_BUCKET = "your_output_bucket"


def extract_email(raw_bytes):

    msg = email.message_from_bytes(
        raw_bytes,
        policy=policy.default
    )

    subject = msg["subject"]
    sender = msg["from"]
    receiver = msg["to"]

    body = ""

    if msg.is_multipart():

        for part in msg.walk():

            if part.get_content_type() == "text/plain":

                body += part.get_content()

    else:

        body = msg.get_content()

    return subject, sender, receiver, body


def analyze_email(subject, body):

    prompt = f"""
You are an AI customer support assistant.

Analyze this email.

Return ONLY valid JSON.

Required format:

{{
    "category":"",
    "priority":"",
    "sentiment":"",
    "summary":"",
    "customer_name":"",
    "issue":"",
    "recommended_team":"",
    "requires_human":true
}}

Subject:
{subject}

Body:
{body}
"""

    response = bedrock.invoke_model(
        modelId="amazon.nova-lite-v1:0",
        body=json.dumps({
            "messages":[
                {
                    "role":"user",
                    "content":[
                        {
                            "text":prompt
                        }
                    ]
                }
            ]
        })
    )

    response_body = json.loads(
        response["body"].read()
    )

    return json.loads(
        response_body["output"]["message"]["content"][0]["text"]
    )


def lambda_handler(event, context):

    for record in event["Records"]:

        bucket = record["s3"]["bucket"]["name"]

        key = record["s3"]["object"]["key"]

        obj = s3.get_object(
            Bucket=bucket,
            Key=key
        )

        raw_email = obj["Body"].read()

        subject, sender, receiver, body = extract_email(raw_email)

        analysis = analyze_email(subject, body)

        analysis["subject"] = subject
        analysis["sender"] = sender
        analysis["receiver"] = receiver
        analysis["processed_at"] = datetime.utcnow().isoformat()

        output_key = key.replace(".eml", ".json")

        s3.put_object(
            Bucket=OUTPUT_BUCKET,
            Key=output_key,
            Body=json.dumps(
                analysis,
                indent=4
            ),
            ContentType="application/json"
        )

    return {
        "statusCode": 200
    }