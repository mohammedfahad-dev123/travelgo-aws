# cognito_auth.py
# Sign-up, email code confirmation, and sign-in with AWS Cognito (email only).
import os

import boto3
from botocore.exceptions import ClientError

REGION = os.getenv("AWS_DEFAULT_REGION", "ap-southeast-2")
CLIENT_ID = os.getenv("COGNITO_CLIENT_ID", "")
_idp = boto3.client("cognito-idp", region_name=REGION)

MESSAGES = {
    "UsernameExistsException": "An account with this email already exists.",
    "NotAuthorizedException": "Incorrect email or password.",
    "UserNotFoundException": "Incorrect email or password.",
    "UserNotConfirmedException": "Please confirm your email first.",
    "CodeMismatchException": "That code is wrong. Check your email and try again.",
    "ExpiredCodeException": "That code has expired. Request a new one.",
    "InvalidPasswordException": "Password needs 8+ characters, with upper and lower case letters and a number.",
    "InvalidParameterException": "Please check the email and password format.",
    "LimitExceededException": "Too many attempts. Wait a few minutes and try again.",
    "TooManyRequestsException": "Too many attempts. Wait a few minutes and try again.",
}


class AuthError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _wrap(e):
    code = e.response["Error"]["Code"]
    msg = e.response["Error"].get("Message", "")
    print("Cognito error:", code, msg)
    raise AuthError(code, MESSAGES.get(code, f"Login failed: {code}"))

def sign_up(email, password):
    try:
        _idp.sign_up(
            ClientId=CLIENT_ID,
            Username=email,
            Password=password,
            UserAttributes=[{"Name": "email", "Value": email}],
        )
    except ClientError as e:
        _wrap(e)


def confirm_sign_up(email, code):
    try:
        _idp.confirm_sign_up(ClientId=CLIENT_ID, Username=email, ConfirmationCode=code)
    except ClientError as e:
        _wrap(e)


def resend_code(email):
    try:
        _idp.resend_confirmation_code(ClientId=CLIENT_ID, Username=email)
    except ClientError as e:
        _wrap(e)


def sign_in(email, password):
    """Check the email and password with Cognito. Returns the user's email and display name."""
    try:
        _idp.initiate_auth(
            ClientId=CLIENT_ID,
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
    except ClientError as e:
        _wrap(e)
    return {"email": email, "name": email.split("@")[0]}