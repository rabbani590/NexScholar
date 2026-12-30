from http.server import HTTPServer, SimpleHTTPRequestHandler
HTTPServer(("0.0.0.0", 9200), SimpleHTTPRequestHandler).serve_forever()
