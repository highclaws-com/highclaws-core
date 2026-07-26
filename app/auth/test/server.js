const express = require('express');
const fs = require('fs');
const path = require('path');
const cookieParser = require('cookie-parser');
const { requireAuthByGatewayOnly } = require('../middleware');

const PORT = process.env.PORT || 3000;
const AUTH_BASE_URL = process.env.AUTH_BASE_URL || "/auth";
const REDIRECT_URL = process.env.REDIRECT_URL || "/login";
const REDIRECT_URL_ARGKEY = process.env.REDIRECT_URL_ARGKEY || "next";
const GATEWAY_DOMAIN = process.env.GATEWAY_DOMAIN || "localhost";
const JWT_COOKIE_NAME = process.env.JWT_COOKIE_NAME || "jwt";

const app = express();
app.use(cookieParser());

function renderTestHtml(req, user = null) {
    let html = fs.readFileSync(path.join(__dirname, 'test.html'), 'utf8');
    html = html.replace(/__AUTH_BASE_URL__/g, AUTH_BASE_URL);
    html = html.replace(/__REDIRECT_URL__/g, REDIRECT_URL);
    html = html.replace(/__REDIRECT_URL_ARGKEY__/g, REDIRECT_URL_ARGKEY);
    html = html.replace(/__USER__/g, user ? JSON.stringify(user, null, 2) : "null");
    html = html.replace(/__PAGE_TITLE__/g, user? "Private Profile & Settings": "Sign In");
    return html;
}

app.get('/login', (req, res) => {
    if (req.query.logout === 'true') {
        res.clearCookie(JWT_COOKIE_NAME, { domain: `.${GATEWAY_DOMAIN}` });
        res.clearCookie(JWT_COOKIE_NAME);
    }
    res.send(renderTestHtml(req));
});

app.get(['/busybot.mjs', '/login/busybot.mjs'], (req, res) => {
    res.sendFile(path.join(__dirname, '..', 'node_modules', 'busybot', 'index.mjs'));
});

// Although the API gateway can protect this route and pass X-User-Uid, we still
// need requireAuthByGatewayOnly here to decode the full JWT. This allows the test
// UI to render and inspect the entire payload (email, role, provider, etc.).
app.get('/private', requireAuthByGatewayOnly, (req, res) => {
    res.send(renderTestHtml(req, req.user));
});

app.listen(PORT, '0.0.0.0', () => {
    console.log(`Test server starting on port ${PORT}`);
    console.log(`AUTH_BASE_URL: ${AUTH_BASE_URL}`);
    console.log(`JWT_COOKIE_NAME: ${JWT_COOKIE_NAME}`);
    console.log(`REDIRECT_URL: ${REDIRECT_URL}`);
    console.log(`REDIRECT_URL_ARGKEY: ${REDIRECT_URL_ARGKEY}`);
});
