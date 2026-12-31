# booking_agent.py
# Agent for one logged-in user. Every tool acts only for user_email,
# which the app takes from the session. The model cannot choose another account.
from strands import Agent, tool
from strands.models import BedrockModel

import booking_service as svc

HELP = {
    "payment": "Pay from the Dashboard using your booking's Pay button. Don't pay twice; "
               "a booking is confirmed once its payment is recorded.",
    "email": "Confirmation emails come from AWS SNS. Check spam, and confirm the subscription email if you haven't.",
    "cancel": "Ask me to cancel, or click Cancel on the Dashboard. Refund terms are not handled in this demo.",
    "booking_missing": "Refresh the Dashboard. If it still doesn't show, open a support ticket with your payment reference.",
    "login": "Check your email and password. If you have no account, register first.",
    "refund": "Refunds are not automated here. I'll open a support ticket so the team can review it.",
}

SYSTEM = (
    "You are TravelGo's booking assistant for one signed-in user.\n"
    "Rules:\n"
    "- Use tools for every route, price, time, and booking. Never invent them.\n"
    "- Label prices: say 'estimated' for bus prices and '2023 fare' for train prices.\n"
    "- Recommend the cheapest option first, and mention cheaper classes if the user wants to save.\n"
    "- Before booking or cancelling, state the operator, class, price, and date, and ask the user to confirm. "
    "Only then call the tool with confirmed=True.\n"
    "- Bookings are DEMO bookings with no real ticket. Say so when you create one.\n"
    "- Payment happens on the site's Dashboard. Never ask for card, bank, or UPI details.\n"
    "- Never promise refunds, availability, or policies. For anything you can't solve, "
    "call open_support_ticket and give the ticket ID.\n"
    "- Keep answers short: the recommendation first, then the reason."
)


def _summary(t):
    keys = ("mode", "source", "destination", "operator", "fare_class",
            "departure", "arrival", "price", "price_source", "distance_km")
    return {k: t.get(k) for k in keys}


def make_agent(user_email):
    if not user_email:
        raise PermissionError("Login required")

    @tool
    def search_options(source: str, destination: str, mode: str = "bus") -> list:
        """List the cheapest options for a route. mode is bus, train, or flight."""
        return [_summary(t) for t in svc.search(source, destination, mode)]

    @tool
    def book_option(source: str, destination: str, mode: str, operator: str,
                    fare_class: str, travel_date: str, confirmed: bool) -> dict:
        """Create a DEMO booking for one option. Call only with confirmed=True,
        after the user has agreed to the operator, class, price, and date.
        travel_date must be YYYY-MM-DD. fare_class can be an empty string for buses."""
        if not confirmed:
            return {"ok": False, "message": "Ask the user to confirm the option first."}
        option = svc.find_option(source, destination, mode, operator, fare_class)
        if not option:
            return {"ok": False, "message": "That option isn't in the data. Search again."}
        key = f"{user_email}|{mode}|{operator}|{fare_class}|{travel_date}"
        booking = svc.create_booking(user_email, option, travel_date, idem_key=key)
        return {"ok": True, "booking_id": booking["booking_id"],
                "price": int(booking["price"]),
                "message": "Demo booking created. Pay it from the Dashboard to confirm it."}

    @tool
    def cancel_booking(booking_id: str, confirmed: bool) -> dict:
        """Cancel one of this user's bookings. Call only with confirmed=True after the user agrees."""
        if not confirmed:
            return {"ok": False, "message": "Ask the user to confirm the cancellation first."}
        return svc.cancel_booking(user_email, booking_id)

    @tool
    def my_bookings() -> list:
        """List this user's bookings with booking ID, status, date, and price."""
        keys = ("booking_id", "status", "type", "details", "date", "price")
        return [{k: str(b.get(k)) for k in keys} for b in svc.list_bookings(user_email)]

    @tool
    def get_help(topic: str) -> str:
        """Answer a common site question. Topics: payment, email, cancel, booking_missing, login, refund."""
        return HELP.get(topic.lower(), "Not covered here. Use open_support_ticket.")

    @tool
    def open_support_ticket(issue: str, booking_id: str = "") -> str:
        """Escalate a problem the agent can't solve, such as a refund review or payment dispute."""
        ticket = svc.open_ticket(user_email, issue, booking_id or None)
        return f"Ticket {ticket} opened. Keep this ID for reference."

    model = BedrockModel(model_id="amazon.nova-micro-v1:0", region_name="ap-southeast-2")
    return Agent(
        model=model,
        system_prompt=SYSTEM,
        tools=[search_options, book_option, cancel_booking, my_bookings,
               get_help, open_support_ticket],
    )