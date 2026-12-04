# Computer networks

## OSI and TCP/IP layers

Layers split networking into parts with clear jobs. Each layer uses the one below and can be changed without changing the others.

The OSI model has seven layers. Physical: bits on a cable or radio. Data link: frames between neighbouring devices, using MAC addresses; switches work here. Network: packets between networks, using IP addresses; routers work here. Transport: communication between programs, using ports; TCP and UDP. Session and presentation: managing conversations, encoding and encryption. Application: HTTP, DNS, SMTP.

The TCP/IP model used in practice has four layers: link, internet, transport and application. The application layer covers the top three OSI layers.

On the way down, each layer adds its own header, which is called encapsulation: an HTTP request goes into a TCP segment, that into an IP packet, and that into an Ethernet frame. The receiver removes the headers in the opposite order.

An IP address identifies a device in the network and may change. A MAC address identifies a network interface inside the local network. ARP finds the MAC address for a known local IP address. A port number selects the program on the device, for example 443 for HTTPS.

## TCP versus UDP

TCP is connection-oriented and reliable. It numbers the bytes, acknowledges what arrived, sends lost parts again and delivers everything in order. Flow control prevents a fast sender from overloading the receiver, and congestion control slows down when the network is overloaded. The price is a handshake before the first data, larger headers and waiting when a packet is lost.

A TCP connection starts with a three-way handshake. The client sends SYN, the server answers SYN-ACK, the client sends ACK. Both sides now know that the other can send and receive, and they have exchanged initial sequence numbers. Closing usually takes four messages, because each direction is closed separately.

UDP simply sends datagrams, without a connection, acknowledgement or order. It is fast and has little overhead. It suits cases where a late packet is useless or the application handles losses itself: voice and video calls, online games, DNS queries. HTTP/3 uses QUIC, which is built on UDP and adds reliability and encryption itself; a lost packet then delays only its own stream.

Choose TCP when every byte matters, such as web pages, files, email and databases.

## HTTP and HTTPS

HTTP is a request and response protocol. A request has a method, a path, headers and sometimes a body. GET reads, POST creates or triggers something, PUT replaces, PATCH changes a part, DELETE removes. A method is safe if it changes nothing, like GET, and idempotent if repeating it has the same effect as doing it once, like PUT and DELETE. POST is not idempotent, so a blind retry may create something twice.

Status codes: 2xx success, 3xx redirect, 4xx the client made an error, 5xx the server failed. Often asked: 201 created, 301 permanent redirect, 304 not modified, 400 bad request, 401 not authenticated, 403 not allowed, 404 not found, 409 conflict, 429 too many requests, 503 unavailable.

HTTP is stateless: each request stands alone, so logins need a cookie or token in each request. HTTP/1.1 keeps connections open, HTTP/2 sends several requests in parallel over one connection, HTTP/3 uses QUIC.

HTTPS is HTTP over TLS. It gives confidentiality, integrity and proof of the server's identity. In the handshake the server presents a certificate signed by a trusted authority, both sides agree on a shared key using asymmetric cryptography, and then use faster symmetric encryption for the data.

## DNS and what happens when you open a URL

DNS translates names into IP addresses. The browser and the operating system check their caches first. Otherwise a resolver, usually of the internet provider or a public one, asks a root server, then the server for the top-level domain such as .com, then the authoritative server of the domain. The answer is cached for its time to live, the TTL. Common record types are A for IPv4, AAAA for IPv6, CNAME for an alias, MX for mail servers and TXT for text such as verification codes.

When you type a URL, the browser parses it and checks its cache. It resolves the name with DNS, opens a TCP connection to port 443 and performs the TLS handshake. Then it sends the HTTP request. The request may pass a content delivery network and a load balancer before an application server handles it, perhaps using a cache and a database. The response comes back with a status code, headers and HTML.

The browser then builds the page: it parses the HTML into the DOM and the CSS into the CSSOM, fetches scripts, styles and images, calculates the layout and paints. In an interview, start with this overview and go deeper wherever the interviewer asks.

## Cookies, sessions and tokens

HTTP does not remember users, so each request must carry proof of the login.

With server-side sessions, the server stores the session and the browser keeps only a random id in a cookie. Logging someone out is easy, because the server deletes the session. Every request needs a lookup, and several servers need a shared store such as Redis.

A JSON Web Token contains claims such as the user id and expiry date and is signed by the server. Any server with the key can check it without a lookup. It is signed but not encrypted, so it must not contain secrets. It stays valid until it expires, so access tokens should be short-lived and combined with a refresh token that the server can revoke.

Cookies should have the attributes HttpOnly, so JavaScript cannot read them, Secure, so they travel only over HTTPS, and SameSite, which limits sending them with requests from other sites.

Cross-site scripting runs foreign JavaScript in your page and can steal tokens from local storage; escape all output. Cross-site request forgery makes the browser send a request with its cookies without the user's intention; use SameSite cookies or anti-forgery tokens.

## CORS and the same-origin policy

An origin is the combination of scheme, host and port. The browser's same-origin policy prevents a script on one origin from reading responses of another. Without it, a malicious page could read your mail in another tab's session.

CORS, cross-origin resource sharing, lets a server relax this rule. The server answers with Access-Control-Allow-Origin and names the permitted origin. For requests that are not simple, for example with a JSON content type, an Authorization header or the method DELETE, the browser first sends a preflight: an OPTIONS request that asks whether method and headers are permitted. Only if the answer allows it, the real request follows.

Common misunderstandings: CORS is enforced by the browser, not by the server. Tools such as curl ignore it, so it does not protect an API and does not replace authentication. The error must be fixed on the server that is called, not in the frontend code. Allowing every origin with * is not possible together with cookies, and it is a bad idea for private data anyway. List the exact origins instead.

## REST, WebSockets and server-sent events

REST models an application as resources with URLs, such as /orders/42, and uses the HTTP methods and status codes as intended. It is stateless, easy to cache and works with any client. Good APIs use plural nouns, pagination for lists, consistent errors, and versioning.

With plain HTTP, the client must ask. For live updates there are several ways. Polling asks every few seconds: simple but wasteful. Long polling keeps the request open until there is something new.

Server-sent events keep one HTTP response open, and the server sends text events through it. They go only from server to client, reconnect automatically in the browser and work over normal HTTP. They suit notifications, progress and text that an AI model writes step by step.

WebSockets start as an HTTP request that is upgraded to a permanent connection in both directions. They suit chat, games and collaborative editing. The server must keep state for each connection, and scaling to several servers needs something like Redis publish/subscribe so that a message reaches users on other machines.

GraphQL lets the client choose the fields in a single endpoint, at the price of harder caching. gRPC sends compact binary messages over HTTP/2 and is common between internal services.
