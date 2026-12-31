# db.py
import os
import boto3

REGION = os.getenv("AWS_DEFAULT_REGION", "ap-southeast-2")

_ddb = boto3.resource("dynamodb", region_name=REGION)
_sns = boto3.client("sns", region_name=REGION)

users = _ddb.Table("travel-Users")
bookings = _ddb.Table("Bookings")
TOPIC_ARN = os.getenv("SNS_TOPIC_ARN", "")


def publish(subject, message):
    """Send an SNS notification. Errors are printed, not raised."""
    if not TOPIC_ARN:
        print("SNS skipped: SNS_TOPIC_ARN is not set")
        return
    try:
        _sns.publish(TopicArn=TOPIC_ARN, Subject=subject, Message=message)
    except Exception as e:
        print("SNS error:", e)