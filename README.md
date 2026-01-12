## Background Email Notifications

This project uses Celery with RabbitMQ to send booking confirmation emails asynchronously.

Workflow:
1. User creates a booking
2. Django saves booking
3. Celery task is triggered using delay()
4. Email is sent in the background without blocking the request

Message Broker: RabbitMQ  
Task Queue: Celery
