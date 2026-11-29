package dev.polarclient.account;

import java.io.ByteArrayOutputStream;
import java.io.EOFException;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Base64;
import java.util.Locale;

import javax.net.ssl.SSLSocket;
import javax.net.ssl.SSLSocketFactory;

/**
 * A small WebSocket client (RFC 6455, text frames only) for Polar's live connection when there's no Polar launcher.
 * Written by hand because the oldest Minecraft we support runs on Java 8, which has no WebSocket client.
 * One thread per connection; it ends when the connection does.
 */
final class LiveSocket implements Runnable {
	interface Listener {
		void onOpen(LiveSocket s);

		void onText(LiveSocket s, String text);

		/** code: the close code the server sent, or 1006 when the connection just dropped. */
		void onClose(LiveSocket s, int code);
	}

	private static final String GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
	private static final int MAX_MESSAGE = 1 << 20;
	private static final SecureRandom RANDOM = new SecureRandom();

	private final URI uri;
	private final Listener listener;
	private volatile Socket socket;
	private volatile OutputStream out;
	private volatile boolean open, closed;
	private int closeCode = 1006;

	/** url: the http(s) address of the WebSocket endpoint, with its query. */
	LiveSocket(String url, Listener listener) {
		this.uri = URI.create(url);
		this.listener = listener;
	}

	void start() {
		Thread t = new Thread(this, "Polar Live");
		t.setDaemon(true);
		t.start();
	}

	boolean isOpen() {
		return open && !closed;
	}

	@Override
	public void run() {
		try {
			connect();
			open = true;
			listener.onOpen(this);
			readLoop();
		} catch (Exception e) {
			// the connection failed or dropped; onClose says so
		} finally {
			open = false;
			closed = true;
			closeSocket();
			listener.onClose(this, closeCode);
		}
	}

	private void connect() throws Exception {
		boolean secure = "https".equalsIgnoreCase(uri.getScheme()) || "wss".equalsIgnoreCase(uri.getScheme());
		String host = uri.getHost();
		int port = uri.getPort() > 0 ? uri.getPort() : secure ? 443 : 80;
		Socket plain = new Socket();
		plain.connect(new InetSocketAddress(host, port), 10000);
		Socket s = plain;
		if (secure) {
			// layered on the connected socket with the host name, so the server gets SNI
			SSLSocket ssl = (SSLSocket) ((SSLSocketFactory) SSLSocketFactory.getDefault()).createSocket(plain, host, port, true);
			ssl.startHandshake();
			s = ssl;
		}
		socket = s;
		s.setSoTimeout(15000); // for the handshake; reads then block until the server says something
		byte[] nonce = new byte[16];
		RANDOM.nextBytes(nonce);
		String key = Base64.getEncoder().encodeToString(nonce);
		String path = (uri.getRawPath() == null || uri.getRawPath().isEmpty() ? "/" : uri.getRawPath())
			+ (uri.getRawQuery() == null ? "" : "?" + uri.getRawQuery());
		String hostHeader = host + (uri.getPort() > 0 ? ":" + uri.getPort() : "");
		String req = "GET " + path + " HTTP/1.1\r\n"
			+ "Host: " + hostHeader + "\r\n"
			+ "Upgrade: websocket\r\n"
			+ "Connection: Upgrade\r\n"
			+ "Sec-WebSocket-Key: " + key + "\r\n"
			+ "Sec-WebSocket-Version: 13\r\n"
			+ "User-Agent: PolarClient\r\n\r\n";
		out = s.getOutputStream();
		out.write(req.getBytes(StandardCharsets.US_ASCII));
		out.flush();
		InputStream in = s.getInputStream();
		String status = readLine(in);
		if (!status.startsWith("HTTP/1.1 101")) throw new IOException("Live connection refused: " + status);
		String accept = null;
		for (String line = readLine(in); !line.isEmpty(); line = readLine(in)) {
			int c = line.indexOf(':');
			if (c > 0 && line.substring(0, c).trim().toLowerCase(Locale.ROOT).equals("sec-websocket-accept")) accept = line.substring(c + 1).trim();
		}
		String expected = Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-1").digest((key + GUID).getBytes(StandardCharsets.US_ASCII)));
		if (!expected.equals(accept)) throw new IOException("Live connection: bad handshake");
		s.setSoTimeout(0);
	}

	private static String readLine(InputStream in) throws IOException {
		ByteArrayOutputStream b = new ByteArrayOutputStream();
		int c;
		while ((c = in.read()) != -1) {
			if (c == '\n') break;
			if (c != '\r') b.write(c);
			if (b.size() > 8192) throw new IOException("Header line too long");
		}
		if (c == -1 && b.size() == 0) throw new EOFException();
		return new String(b.toByteArray(), StandardCharsets.ISO_8859_1);
	}

	private void readLoop() throws IOException {
		InputStream in = socket.getInputStream();
		ByteArrayOutputStream message = null;
		while (!closed) {
			int b0 = in.read(), b1 = in.read();
			if (b0 < 0 || b1 < 0) throw new EOFException();
			boolean fin = (b0 & 0x80) != 0;
			int opcode = b0 & 0x0F;
			boolean masked = (b1 & 0x80) != 0;
			long len = b1 & 0x7F;
			if (len == 126) len = (readByte(in) << 8) | readByte(in);
			else if (len == 127) {
				len = 0;
				for (int i = 0; i < 8; i++) len = (len << 8) | readByte(in);
			}
			if (len < 0 || len > MAX_MESSAGE) throw new IOException("Frame too big");
			byte[] mask = null;
			if (masked) {
				mask = new byte[4];
				readFully(in, mask);
			}
			byte[] payload = new byte[(int) len];
			readFully(in, payload);
			if (mask != null) for (int i = 0; i < payload.length; i++) payload[i] ^= mask[i & 3];
			switch (opcode) {
				case 0x1: // text
				case 0x0: // continuation
					if (opcode == 0x1) message = new ByteArrayOutputStream();
					if (message == null) break;
					message.write(payload);
					if (message.size() > MAX_MESSAGE) throw new IOException("Message too big");
					if (fin) {
						String text = new String(message.toByteArray(), StandardCharsets.UTF_8);
						message = null;
						listener.onText(this, text);
					}
					break;
				case 0x8: // close
					closeCode = payload.length >= 2 ? ((payload[0] & 0xFF) << 8) | (payload[1] & 0xFF) : 1005;
					send(0x8, payload.length >= 2 ? new byte[] {payload[0], payload[1]} : new byte[0]);
					return;
				case 0x9: // ping
					send(0xA, payload);
					break;
				default: // pong, binary: ignored
					break;
			}
		}
	}

	private static int readByte(InputStream in) throws IOException {
		int b = in.read();
		if (b < 0) throw new EOFException();
		return b;
	}

	private static void readFully(InputStream in, byte[] buf) throws IOException {
		int off = 0;
		while (off < buf.length) {
			int n = in.read(buf, off, buf.length - off);
			if (n < 0) throw new EOFException();
			off += n;
		}
	}

	/** Sends a text message; false when the connection is gone. */
	boolean sendText(String text) {
		try {
			send(0x1, text.getBytes(StandardCharsets.UTF_8));
			return true;
		} catch (IOException e) {
			close();
			return false;
		}
	}

	/** Every frame a client sends is masked (the protocol requires it). */
	private synchronized void send(int opcode, byte[] payload) throws IOException {
		OutputStream o = out;
		if (o == null) throw new IOException("Not connected");
		ByteArrayOutputStream f = new ByteArrayOutputStream(payload.length + 14);
		f.write(0x80 | opcode);
		int n = payload.length;
		if (n < 126) f.write(0x80 | n);
		else if (n < 65536) {
			f.write(0x80 | 126);
			f.write(n >>> 8);
			f.write(n & 0xFF);
		} else {
			f.write(0x80 | 127);
			for (int i = 7; i >= 0; i--) f.write(i >= 4 ? 0 : (n >>> (8 * i)) & 0xFF);
		}
		byte[] mask = new byte[4];
		RANDOM.nextBytes(mask);
		f.write(mask);
		for (int i = 0; i < n; i++) f.write(payload[i] ^ mask[i & 3]);
		o.write(f.toByteArray());
		o.flush();
	}

	/** Closes the connection (the reading thread then ends and reports it). */
	void close() {
		if (closed) return;
		closed = true;
		try {
			send(0x8, new byte[] {0x03, (byte) 0xE8}); // 1000: normal
		} catch (IOException ignored) {
			// already gone
		}
		closeSocket();
	}

	private void closeSocket() {
		Socket s = socket;
		if (s == null) return;
		try {
			s.close();
		} catch (IOException ignored) {
			// already closed
		}
	}
}
