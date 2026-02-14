# Curtin Knowledge Hub — AI Chatbot (ML Module)

## What this chatbot does
Helps students with:
- bookings (study room / seat booking)
- renewals (renew borrowed items)
- book updates (latest edition / version)
- availability and stock checks
- guided help / FAQs

## Intents
- booking_request
- renewal_request
- book_update_request
- check_availability_stock
- help_faq
- greeting
- fallback

POST /predict-intent

Request:
{
   "text": "Is Introduction to Algorithms available?" 
}

Response:
{
  "intent": "check_availability_stock",
  "confidence": 0.93
}