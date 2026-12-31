# travelgo-aws
Full-stack travel booking platform (buses, trains, flights, hotels) built with Flask, AWS DynamoDB, SNS notifications, and a Strands AI travel assistant.
TravelGo

A travel booking web app for buses and trains, with user sign-up and login through AWS Cognito, bookings stored in DynamoDB, email notifications through Amazon SNS, and an AI travel assistant built with the Strands Agents SDK on Amazon Bedrock.

Data note: the train fares are from a 2023 dataset, and the bus prices are estimates based on distance. Bookings are demo bookings with no real tickets. Payments are simulated; no money is taken.

Features
Account sign-up with email confirmation. Users register with an email and password, then confirm a 6-digit code sent by email (Amazon Cognito).
Login and sessions. Protected pages redirect to the login page when the user isn't signed in.
Search buses and trains between cities, filtered by the day a train runs.
Booking and payment flow. A booking is saved as PENDING_PAYMENT and becomes CONFIRMED after payment, with a Pay button on the Dashboard.
Email notifications. A confirmation email is sent when a booking is paid, and a cancellation email when it's cancelled (Amazon SNS).
Dashboard. Shows the user's bookings, their status, and Pay or Cancel buttons.
AI travel assistant. Users ask in plain language. The agent searches options, recommends the cheapest, and creates demo bookings only after the user confirms.
Architecture
Browser
   │
   ▼
Flask app (app.py) ── templates/page.html
   │
   ├── cognito_auth.py ──────► Amazon Cognito (sign-up, confirm, sign-in)
   │
   ├── db.py ────────────────► Amazon DynamoDB (travel-Users, Bookings)
   │             └───────────► Amazon SNS (BookingConfirmation topic → email)
   │
   ├── booking_agent.py ─────► Strands Agent ──► Amazon Bedrock (Nova Micro)
   │        │
   │        ▼
   └── booking_service.py ───► search, bookings, cancellations, audit log
            │
            ▼
        utils/data.py ◄─── processed/transport.jsonl (cleaned data)
Component	Role
app.py	Routes: pages, login, booking, payment, dashboard
cognito_auth.py	Sign-up, confirmation, and sign-in with Cognito
db.py	DynamoDB tables and SNS publishing
booking_service.py	Business rules shared by the website and the agent
booking_agent.py	The AI agent and its tools, limited to the signed-in user
utils/data.py	Loads the cleaned transport data
clean_transport.py	Builds processed/ from the raw datasets
templates/page.html	Shared layout and styles
Data
Mode	Source	Price
Train	Indian Railways schedules and 2023 fares (Kaggle dataset)	2023 fare snapshot
Bus	India Bus Atlas (MIT licence), built from GTFS bus feeds	Estimated from distance
Airports	OurAirports (public domain)	Not used for booking yet

clean_transport.py converts the raw files in datasets/ into processed/transport.jsonl, which the app reads. Each record follows one standard schema, described in processed/schema.json.

The raw datasets/ folder is not in this repository. Download the sources and run the cleaning script to rebuild processed/.

Requirements
Python 3.10 or newer
An AWS account with access to Cognito, DynamoDB, SNS, and Bedrock in ap-southeast-2
Ollama is not needed; the agent uses Bedrock

Python packages (install with pip):

flask
boto3
werkzeug
markupsafe
python-dotenv
strands-agents
pytest
Setup
1. Clone and create a virtual environment
bash
git clone https://github.com/mohammedfahad-dev123/travelgo-aws.git
cd travelgo-aws
python -m venv venv
venv\Scripts\activate          # Windows
pip install flask boto3 werkzeug markupsafe python-dotenv strands-agents pytest
2. Create the AWS resources

In region ap-southeast-2:

DynamoDB: create two tables, both with on-demand billing.
travel-Users: partition key email (String)
Bookings: partition key email (String), sort key booking_id (String)
SNS: create a standard topic named BookingConfirmation, and subscribe your email address. Confirm the subscription from the email AWS sends.
Cognito: create a user pool with Email as the only sign-in option, email verification on, and self-registration enabled. Then create an app client with no client secret and ALLOW_USER_PASSWORD_AUTH enabled.
Bedrock: request model access for amazon.nova-micro-v1:0 in ap-southeast-2.
IAM: create a user with DynamoDB, SNS, Cognito, and Bedrock access, and create its access key for the CLI.
3. Configure the CLI
bash
aws configure

Enter the access key, secret, ap-southeast-2, and json. Never store these in the project.

4. Create your .env file

Copy the example file and fill in your values:

bash
copy .env.example .env
Variable	Meaning
COGNITO_CLIENT_ID	The app client ID from the Cognito user pool
AWS_DEFAULT_REGION	ap-southeast-2
SNS_TOPIC_ARN	The ARN of the BookingConfirmation topic
SECRET_KEY	A long random string (generate with python -c "import secrets; print(secrets.token_hex(32))")

The .env file is ignored by Git and must not be committed.

5. Run the app
bash
python app.py

Open http://127.0.0.1:8000.

Using the app
Register with an email and a password of 8+ characters (upper and lower case, and a number).
Enter the 6-digit code from the email on the Confirm page.
Log in.
Search for a bus or train between two cities, and click Book.
Pay with a payment method and reference. The booking becomes confirmed and you receive an email.
Dashboard: view bookings, pay pending ones, or cancel.
Assistant: ask in plain language, for example "Cheapest train from Hyderabad to Bangalore on 2026-12-26." Confirm the option when the assistant asks; it then creates a demo booking.
Project structure
travel-go-aws/
├── app.py                 Flask routes
├── cognito_auth.py        Cognito sign-up, confirm, sign-in
├── db.py                  DynamoDB and SNS helpers
├── booking_service.py     Shared booking rules and audit log
├── booking_agent.py       AI agent and tools
├── clean_transport.py     Builds processed/ from raw datasets
├── templates/
│   └── page.html          Layout and styles
├── utils/
│   ├── __init__.py
│   └── data.py            Loads processed/transport.jsonl
├── processed/             Cleaned data the app reads
├── .env.example           Placeholder settings (safe to share)
├── .gitignore
└── README.md
Security notes
Passwords are handled by Cognito, never stored by the app.
Protected routes check the session before running.
The AI agent acts only for the signed-in user. It cannot choose another account, and it must get the user's confirmation before booking or cancelling.
Card or bank details are never requested by the agent.
Secrets live in .env and in the AWS CLI configuration, not in the code.

Known limits: payments are simulated, the login flow doesn't have rate limiting or CSRF protection yet, and the secret key defaults to a development value if .env is missing.

##Limitations
Bookings are demo bookings; no real tickets are issued.
Train fares are from 2023 and may be out of date.
Bus prices are estimates from distance, not real fares.
Flights are not bookable yet.
The bus dataset is mostly intrastate, so many intercity routes have no records.
##Roadmap
Email when a booking is created, not only when it's paid
Login rate limiting and CSRF protection
Seat selection and search filters
Reminder emails sent by AWS Lambda on a daily schedule
Tests in GitHub Actions and a Docker image
Licence and credits
Bus data: India Bus Atlas (MIT licence), built from the reclaimchennai/India_GTFS feeds.
Airport data: OurAirports (public domain).
Train data: Indian Railways schedule and fare dataset from Kaggle, check its licence page before reuse.
