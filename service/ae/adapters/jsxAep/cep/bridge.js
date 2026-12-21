const http = require('http');

const maxBodyBytes = 512 * 1024;

function createAeBridge(evalScript) {
    let evaluating = false;
    return http.createServer((request, response) => {
        function send(status, body) {
            if (response.writableEnded || response.destroyed) return;
            response.writeHead(status, {'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store'});
            response.end(body);
        }

        const port = request.socket.localPort;
        if (request.headers.origin !== undefined ||
            ![`127.0.0.1:${port}`, `localhost:${port}`].includes(request.headers.host)) {
            request.resume();
            return send(403, 'Local clients only.');
        }
        if (request.url !== '/') return send(404, 'Unknown endpoint.');
        if (request.method === 'GET') return send(200, 'AfterEffects is alive');
        if (request.method !== 'POST') return send(405, 'Expected GET or POST.');
        const contentType = (request.headers['content-type'] || '').split(';')[0].trim().toLowerCase();
        if (contentType !== 'application/json') {
            request.resume();
            return send(415, 'Expected application/json.');
        }

        const chunks = [];
        let size = 0;
        request.on('data', (chunk) => {
            if (response.writableEnded) return;
            size += chunk.length;
            if (size > maxBodyBytes) {
                chunks.length = 0;
                send(413, 'JSX request is too large.');
                return;
            }
            chunks.push(chunk);
        });
        request.on('end', () => {
            if (response.writableEnded || response.destroyed) return;
            let payload;
            try {
                payload = JSON.parse(Buffer.concat(chunks).toString('utf8'));
            } catch (error) {
                return send(400, 'Invalid JSON.');
            }
            if (!payload || typeof payload.to_eval !== 'string' || !payload.to_eval.trim()) {
                return send(400, 'Expected to_eval with JSX source.');
            }
            if (evaluating) return send(409, 'AfterEffects is busy');
            evaluating = true;
            try {
                evalScript(payload.to_eval, (result) => {
                    evaluating = false;
                    send(200, result);
                });
            } catch (error) {
                evaluating = false;
                send(502, 'Unable to call After Effects.');
            }
        });
    });
}

if (typeof module !== 'undefined') module.exports = createAeBridge;
