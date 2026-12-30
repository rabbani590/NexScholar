"""Start the API with payments pointed at the stand-in. The app itself has no such switch, on purpose."""

import uvicorn

from app.main import app
from app.modules.billing.providers.razorpay import RazorpayProvider

RazorpayProvider.base_url = "http://fakes:9200"

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=True, forwarded_allow_ips="*")
