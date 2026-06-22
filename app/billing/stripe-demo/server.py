import json
import os

from flask import Flask, jsonify, request
import stripe

client = stripe.StripeClient(os.environ['STRIPE_SECRET_KEY'])
app = Flask(__name__, static_url_path='/pay', static_folder='public')

YOUR_DOMAIN = os.getenv('YOUR_DOMAIN', 'http://localhost:4242')
PRICES = {
    'subscription': ('subscription', os.environ['STRIPE_RECURRING_PRICE_ID']),
    'one_time': ('payment', os.environ['STRIPE_ONE_TIME_PRICE_ID']),
}
CUSTOMERS = {}


def raw(stripe_object):
    return stripe_object._to_dict_recursive()


@app.post('/pay/create-checkout-session')
def create_checkout_session():
    mode, price = PRICES[request.json['checkout_type']]
    auto_renew = request.json.get('auto_renew', True)
    params = {
        'line_items': [{'price': price, 'quantity': 1}],
        'mode': mode,
        'customer_email': request.json['email'],
        'metadata': {'user_id': request.json['metadata_user_id']},
    }
    if request.json['checkout_ui'] == 'embedded':
        params['ui_mode'] = 'embedded_page'
        params['return_url'] = YOUR_DOMAIN + '/pay/portal.html?session_id={CHECKOUT_SESSION_ID}'
    else:
        params['success_url'] = YOUR_DOMAIN + '/pay/portal.html?session_id={CHECKOUT_SESSION_ID}'
        params['cancel_url'] = YOUR_DOMAIN + '/pay/checkout.html'
    if mode == 'payment':
        params['customer_creation'] = 'always'
    elif not auto_renew:
        params['custom_text'] = {
            'submit': {
                'message': 'You will be charged once for this billing period. It will not renew automatically.'
            }
        }
    session = client.v1.checkout.sessions.create(params=params)
    return jsonify(clientSecret=session.client_secret, next_url=session.url)


def customer_info(customer_id):
    customer = client.v1.customers.retrieve(customer_id)
    checkout_sessions = client.v1.checkout.sessions.list(params={'customer': customer_id})
    subscriptions = client.v1.subscriptions.list(params={'customer': customer_id, 'status': 'all'})
    payment_intents = client.v1.payment_intents.list(params={'customer': customer_id})
    CUSTOMERS[customer_id] = {
        'customer': raw(customer),
        'checkout_sessions': raw(checkout_sessions),
        'is_subscribed': any(subscription.status in ['active', 'trialing'] for subscription in subscriptions.data),
        'subscriptions': raw(subscriptions),
        'payment_intents': raw(payment_intents),
    }
    return CUSTOMERS[customer_id]


@app.get('/pay/session-status')
def session_status():
    session = client.v1.checkout.sessions.retrieve(request.args['session_id'])
    return jsonify(
        mode=session.mode,
        status=session.status,
        customer=session.customer,
        customer_email=session.customer_details.email,
        metadata=raw(session.metadata),
        customer_info=customer_info(session.customer),
    )


@app.get('/pay/customer-info')
def get_customer_info():
    return jsonify(customer_info(request.args['customer_id']))


@app.post('/pay/webhook/stripe')
def stripe_webhook():
    print(json.dumps(request.json, indent=2), flush=True)
    return jsonify(received=True)


if __name__ == '__main__':
    app.run(port=4242)
