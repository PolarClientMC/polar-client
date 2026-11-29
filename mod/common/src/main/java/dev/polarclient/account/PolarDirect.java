package dev.polarclient.account;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.polarclient.platform.Platform;
import net.fabricmc.loader.api.FabricLoader;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.util.ArrayDeque;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;

/**
 * Polar without the Polar launcher ("direct mode"): the game signs in to the Polar server itself and talks to it
 * directly, for cosmetics, Polar skins, the badge, coins and friends. Used whenever the game wasn't started by the Polar
 * launcher: Polar PE on Android, and the Polar jar in other launchers. LauncherBridge sends its Polar calls here then,
 * so the rest of the mod doesn't need to know which one it's talking to.
 *
 * Sign-in is the same as the launcher's: an offline profile signs in by name, with a Polar key kept in the config
 * folder; a Microsoft account proves itself through Minecraft's session server with the game's own session.
 */
public final class PolarDirect {
	/** The Polar server; tools/server.js keeps this in step with the launcher's serverUrl when deploying. */
	public static final String DEFAULT_SERVER = "https://polar-client.polarclientminecraft.workers.dev";

	private static final Pattern FILE = Pattern.compile("^(catalog\\.json|badge\\.png|(models|textures|thumbs|tags)/[a-z0-9_]+\\.(json|png)|skins/[a-f0-9]{16}\\.png)$");
	private static final Pattern SKIN_FILE = Pattern.compile("^skins/[a-f0-9]{16}\\.png$");
	private static final Pattern NAME = Pattern.compile("^[A-Za-z0-9_]{3,16}$");
	private static final Pattern KEY = Pattern.compile("^[0-9a-f]{64}$");
	private static final long PING_EVERY = 25000;
	private static final int MAX_EVENTS = 40;

	private static final Object LOCK = new Object();
	private static String tokenUuid, token, tokenName;
	private static long tokenExpires, nextTry;
	private static int failures;
	private static String lastError;

	private static final Set<String> CHECKED = ConcurrentHashMap.newKeySet();
	private static final ArrayDeque<JsonObject> EVENTS = new ArrayDeque<JsonObject>();

	private static volatile LiveSocket live;
	private static volatile String liveUuid;
	private static volatile long nextLive, lastPing;
	private static volatile int liveRetry;
	private static volatile boolean liveStopped;
	private static volatile String whereState = "menu", whereServer;
	private static String server;

	private PolarDirect() {
	}

	/** Direct mode is on unless turned off with -Dpolar.direct=false. */
	public static boolean enabled() {
		return !"false".equalsIgnoreCase(System.getProperty("polar.direct")) && !server().isEmpty();
	}

	/** The Polar server's address: -Dpolar.server or POLAR_SERVER, otherwise the built-in one. */
	static String server() {
		if (server == null) {
			String s = System.getProperty("polar.server");
			if (s == null || s.trim().isEmpty()) s = System.getenv("POLAR_SERVER");
			if (s == null || s.trim().isEmpty()) s = DEFAULT_SERVER;
			s = s.trim().replaceAll("/+$", "");
			server = s.startsWith("https://") || s.startsWith("http://127.0.0.1") || s.startsWith("http://localhost") ? s : "";
		}
		return server;
	}

	// ---------------------------------------------------------------- the launcher's /polar/... calls, answered here

	/** What LauncherBridge.polar() gets when there's no launcher. Throws IllegalStateException with a readable message. */
	static JsonObject handle(String method, String path, String body) {
		if ("GET".equals(method) && "/polar/state".equals(path)) return state();
		if ("GET".equals(method) && "/polar/events".equals(path)) return events();
		if ("POST".equals(method) && "/polar/players".equals(path)) {
			JsonObject b = parse(body);
			JsonArray ids = new JsonArray();
			if (b.has("uuids") && b.get("uuids").isJsonArray()) {
				int n = 0;
				for (JsonElement e : b.getAsJsonArray("uuids")) {
					if (n++ >= 200) break;
					ids.add(e);
				}
			}
			JsonObject req = new JsonObject();
			req.add("uuids", ids);
			JsonObject r = api("POST", "/v1/players", req);
			JsonObject out = new JsonObject();
			out.add("players", r.has("players") && r.get("players").isJsonObject() ? r.get("players") : new JsonObject());
			return out;
		}
		if ("POST".equals(method) && "/polar/api".equals(path)) {
			JsonObject b = parse(body);
			String m = b.has("method") ? b.get("method").getAsString() : "";
			String p = b.has("path") ? b.get("path").getAsString() : "";
			if (!p.startsWith("/v1/")) throw new IllegalStateException("Not allowed");
			return api(m, p, "GET".equals(m) ? null : b.get("body"));
		}
		throw new IllegalStateException("This needs the Polar launcher.");
	}

	/** Signs in when needed and keeps the live connection up; never throws. */
	static JsonObject state() {
		JsonObject o = new JsonObject();
		o.addProperty("configured", true);
		String uuid = null, name = null;
		try {
			String[] s = session();
			uuid = s[0];
			name = s[2];
			keepLive(s);
		} catch (RuntimeException e) {
			// not signed in (yet): Cosmetics asks again in a few seconds
		}
		o.addProperty("signedIn", uuid != null);
		if (uuid != null) {
			o.addProperty("uuid", uuid);
			o.addProperty("name", name);
		}
		LiveSocket l = live;
		o.addProperty("online", l != null && l.isOpen());
		if (uuid == null && lastError != null) o.addProperty("error", lastError);
		return o;
	}

	private static JsonObject events() {
		JsonArray arr = new JsonArray();
		synchronized (EVENTS) {
			while (!EVENTS.isEmpty()) arr.add(EVENTS.poll());
		}
		JsonObject o = new JsonObject();
		o.add("events", arr);
		return o;
	}

	/** Where you are, for friends ("menu", "singleplayer", "server" with its address, or "hidden"). */
	static void where(String state, String srv) {
		whereState = state;
		whereServer = "server".equals(state) ? srv : null;
		sendWhere(live);
	}

	// ---------------------------------------------------------------- who is playing, and signing in

	private static final class Who {
		final String uuid, name, accessToken;
		final boolean offline;

		Who(String uuid, String name, String accessToken, boolean offline) {
			this.uuid = uuid;
			this.name = name;
			this.accessToken = accessToken;
			this.offline = offline;
		}
	}

	/** Minecraft's id for an offline player of this name. */
	public static UUID offlineUuid(String name) {
		return UUID.nameUUIDFromBytes(("OfflinePlayer:" + name).getBytes(StandardCharsets.UTF_8));
	}

	private static Who who() {
		Platform p = Platform.get();
		if (p == null) throw new IllegalStateException("The game isn't ready yet.");
		String name = p.userName();
		UUID id = p.userId();
		if (name == null || id == null) throw new IllegalStateException("No player signed in.");
		String access = p.userAccessToken();
		// an offline launcher gives the offline id and no real session token
		boolean offline = id.equals(offlineUuid(name)) || access == null || access.length() < 20;
		return new Who(id.toString().toLowerCase(Locale.ROOT), name, access, offline);
	}

	/** { uuid, token, name } for the player in the game; signs in (or again) when needed. */
	private static String[] session() {
		Who w = who();
		synchronized (LOCK) {
			long now = System.currentTimeMillis();
			if (token != null && w.uuid.equals(tokenUuid) && tokenExpires > now + 60000) return new String[] {tokenUuid, token, tokenName};
			if (!w.uuid.equals(tokenUuid)) {
				// another account: start over
				nextTry = 0;
				failures = 0;
				dropLive();
			}
			if (now < nextTry) throw new IllegalStateException(lastError != null ? lastError : "Signing in to Polar...");
			try {
				JsonObject v = w.offline ? signInOffline(w) : signInMicrosoft(w);
				token = str(v, "token");
				tokenUuid = dashed(str(v, "uuid"));
				tokenName = str(v, "name");
				tokenExpires = v.has("expires") ? v.get("expires").getAsLong() : now + 3600000L;
				failures = 0;
				lastError = null;
				return new String[] {tokenUuid, token, tokenName};
			} catch (RuntimeException e) {
				token = null;
				tokenUuid = w.uuid;
				lastError = e.getMessage();
				nextTry = now + Math.min(300000L, 15000L << Math.min(failures++, 5));
				throw e instanceof IllegalStateException ? (IllegalStateException) e : new IllegalStateException(e.getMessage());
			}
		}
	}

	private static void forgetToken() {
		synchronized (LOCK) {
			token = null;
			nextTry = 0;
		}
	}

	private static JsonObject signInOffline(Who w) {
		if (!NAME.matcher(w.name).matches()) throw new IllegalStateException("Offline profile names are 3-16 letters, numbers or underscores.");
		JsonObject b = new JsonObject();
		b.addProperty("name", w.name);
		b.addProperty("key", offlineKey(w.uuid));
		return request("POST", "/v1/auth/offline", b, null, 15000);
	}

	private static JsonObject signInMicrosoft(Who w) {
		String challenge = str(request("POST", "/v1/auth/challenge", null, null, 15000), "challenge");
		JsonObject join = new JsonObject();
		join.addProperty("accessToken", w.accessToken);
		join.addProperty("selectedProfile", w.uuid.replace("-", ""));
		join.addProperty("serverId", challenge);
		int status;
		try {
			status = send("POST", "https://sessionserver.mojang.com/session/minecraft/join", join.toString(), null, 15000).status;
		} catch (IOException e) {
			throw new IllegalStateException("Can't reach Minecraft's servers to sign you in.");
		}
		if (status != 204 && status != 200) throw new IllegalStateException("Minecraft refused the sign-in (" + status + "). Sign in to your account again.");
		JsonObject v = new JsonObject();
		v.addProperty("name", w.name);
		v.addProperty("challenge", challenge);
		for (int attempt = 0; ; attempt++) {
			try {
				return request("POST", "/v1/auth/verify", v, null, 15000);
			} catch (PolarError e) {
				if ("mojang-unreachable".equals(e.code) && !v.has("mcToken")) {
					// Minecraft won't answer the Polar server: it checks the token with Minecraft itself
					v.addProperty("mcToken", w.accessToken);
					continue;
				}
				if (e.status == 401 && attempt == 0) {
					sleep(1500); // Minecraft can take a moment to see the join
					continue;
				}
				throw e;
			}
		}
	}

	/** An offline profile's Polar key, made the first time and then kept in the config folder. */
	private static String offlineKey(String uuid) {
		Path file = dir().resolve("polar-key-" + uuid + ".txt");
		try {
			if (Files.exists(file)) {
				String k = new String(Files.readAllBytes(file), StandardCharsets.UTF_8).trim().toLowerCase(Locale.ROOT);
				if (KEY.matcher(k).matches()) return k;
			}
			byte[] b = new byte[32];
			new SecureRandom().nextBytes(b);
			StringBuilder sb = new StringBuilder();
			for (byte x : b) sb.append(String.format("%02x", x & 0xFF));
			Files.createDirectories(file.getParent());
			Files.write(file, sb.toString().getBytes(StandardCharsets.UTF_8));
			return sb.toString();
		} catch (IOException e) {
			throw new IllegalStateException("Couldn't save your Polar key.");
		}
	}

	// ---------------------------------------------------------------- API calls and files

	/** A call to the Polar server as the player; a token the server no longer takes is replaced once. */
	static JsonObject api(String method, String path, JsonElement body) {
		String[] s = session();
		try {
			return request(method, path, body, s[1], 15000);
		} catch (PolarError e) {
			if (e.status != 401) throw e;
			forgetToken();
			return request(method, path, body, session()[1], 15000);
		}
	}

	/** A cosmetics file (catalog, models, textures) or a Polar skin, cached in the config folder. */
	static byte[] file(String rel, int timeoutMs) {
		if (rel == null || !FILE.matcher(rel).matches()) throw new IllegalStateException("No such file");
		boolean skin = SKIN_FILE.matcher(rel).matches(); // named by hash: never changes
		Path file = dir().resolve("cache").resolve(rel.replace('/', java.io.File.separatorChar));
		Path meta = file.resolveSibling(file.getFileName() + ".etag");
		boolean cached = Files.exists(file);
		try {
			if (cached && (skin || CHECKED.contains(rel))) return Files.readAllBytes(file);
			String etag = cached && Files.exists(meta) ? new String(Files.readAllBytes(meta), StandardCharsets.UTF_8).trim() : null;
			Reply r;
			try {
				r = send("GET", server() + (skin ? "/v1/" : "/cosmetics/") + rel, null, etag, timeoutMs);
			} catch (IOException e) {
				if (cached) return Files.readAllBytes(file);
				throw new IllegalStateException("Couldn't reach the Polar server.");
			}
			if (r.status == 304 && cached) {
				CHECKED.add(rel);
				return Files.readAllBytes(file);
			}
			if (r.status != 200) {
				if (cached) return Files.readAllBytes(file);
				throw new IllegalStateException("The Polar server couldn't send " + rel + " (" + r.status + ")");
			}
			Files.createDirectories(file.getParent());
			Path tmp = file.resolveSibling(file.getFileName() + ".part");
			Files.write(tmp, r.body);
			Files.move(tmp, file, java.nio.file.StandardCopyOption.REPLACE_EXISTING);
			if (r.etag != null) Files.write(meta, r.etag.getBytes(StandardCharsets.UTF_8));
			else Files.deleteIfExists(meta);
			CHECKED.add(rel);
			return r.body;
		} catch (IOException e) {
			throw new IllegalStateException("Couldn't save " + rel + ".");
		}
	}

	private static Path dir() {
		return FabricLoader.getInstance().getConfigDir().resolve("polarclient-direct");
	}

	// ---------------------------------------------------------------- the live connection (online status, coins, invites)

	private static void keepLive(String[] s) {
		LiveSocket l = live;
		if (l != null && s[0].equals(liveUuid)) {
			long now = System.currentTimeMillis();
			if (l.isOpen() && now - lastPing >= PING_EVERY) {
				lastPing = now;
				l.sendText("ping");
			}
			return;
		}
		if (l != null) dropLive();
		if (liveStopped || System.currentTimeMillis() < nextLive) return;
		final String uuid = s[0];
		String url;
		try {
			url = server() + "/v1/live?token=" + URLEncoder.encode(s[1], "UTF-8");
		} catch (java.io.UnsupportedEncodingException e) {
			return;
		}
		LiveSocket fresh = new LiveSocket(url, new LiveSocket.Listener() {
			@Override
			public void onOpen(LiveSocket sock) {
				liveRetry = 0;
				lastPing = System.currentTimeMillis();
				sendWhere(sock);
			}

			@Override
			public void onText(LiveSocket sock, String text) {
				received(text);
			}

			@Override
			public void onClose(LiveSocket sock, int code) {
				if (live != sock) return;
				live = null;
				liveUuid = null;
				if (code == 4003) {
					liveStopped = true; // blocked by an admin
					return;
				}
				if (code == 4000) {
					// replaced by another connection on this account (the game opened elsewhere): wait longer
					nextLive = System.currentTimeMillis() + 120000;
					return;
				}
				nextLive = System.currentTimeMillis() + Math.min(60000L, 2000L << Math.min(liveRetry++, 5));
			}
		});
		live = fresh;
		liveUuid = uuid;
		fresh.start();
	}

	private static void dropLive() {
		LiveSocket l = live;
		live = null;
		liveUuid = null;
		liveStopped = false;
		nextLive = 0;
		if (l != null) l.close();
	}

	private static void sendWhere(LiveSocket l) {
		if (l == null || !l.isOpen()) return;
		JsonObject o = new JsonObject();
		o.addProperty("type", "where");
		o.addProperty("state", whereState);
		if (whereServer != null) o.addProperty("server", whereServer);
		l.sendText(o.toString());
	}

	/** Coins, invites, friend requests, messages and party news: kept for the game to pick up (like the launcher does). */
	@SuppressWarnings("deprecation")
	static void received(String text) {
		JsonObject msg;
		try {
			JsonElement e = new JsonParser().parse(text);
			if (!e.isJsonObject()) return;
			msg = e.getAsJsonObject();
		} catch (RuntimeException e) {
			return;
		}
		String type = str(msg, "type");
		if ("coins".equals(type)) {
			JsonObject ev = new JsonObject();
			ev.addProperty("type", "coins");
			ev.addProperty("coins", msg.has("coins") ? msg.get("coins").getAsInt() : 0);
			msg = ev;
		} else if (!"invite".equals(type) && !"friends".equals(type) && !"dm".equals(type) && !"party".equals(type) && !"typing".equals(type)) {
			return;
		}
		synchronized (EVENTS) {
			EVENTS.add(msg);
			while (EVENTS.size() > MAX_EVENTS) EVENTS.poll();
		}
	}

	// ---------------------------------------------------------------- HTTP

	/** A refusal from the Polar server: its message, status and code (e.g. "mojang-unreachable"). */
	static final class PolarError extends IllegalStateException {
		private static final long serialVersionUID = 1L;
		final int status;
		final String code;

		PolarError(String message, int status, String code) {
			super(message);
			this.status = status;
			this.code = code;
		}
	}

	private static final class Reply {
		final int status;
		final byte[] body;
		final String etag;

		Reply(int status, byte[] body, String etag) {
			this.status = status;
			this.body = body;
			this.etag = etag;
		}
	}

	@SuppressWarnings("deprecation")
	private static JsonObject request(String method, String path, JsonElement body, String bearer, int timeoutMs) {
		Reply r;
		try {
			r = send(method, server() + path, body == null ? null : body.toString(), null, timeoutMs, bearer);
		} catch (IOException e) {
			throw new IllegalStateException("Couldn't reach the Polar server.");
		}
		JsonObject o;
		try {
			String text = new String(r.body, StandardCharsets.UTF_8);
			JsonElement e = text.isEmpty() ? new JsonObject() : new JsonParser().parse(text);
			o = e.isJsonObject() ? e.getAsJsonObject() : new JsonObject();
		} catch (RuntimeException e) {
			throw new PolarError("The Polar server sent an unexpected reply (" + r.status + ")", r.status, "");
		}
		if (r.status < 200 || r.status >= 300) {
			String err = str(o, "error");
			throw new PolarError(err.isEmpty() ? "The Polar server refused (" + r.status + ")" : err, r.status, str(o, "code"));
		}
		return o;
	}

	private static Reply send(String method, String url, String body, String etag, int timeoutMs) throws IOException {
		return send(method, url, body, etag, timeoutMs, null);
	}

	private static Reply send(String method, String url, String body, String etag, int timeoutMs, String bearer) throws IOException {
		HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
		c.setRequestMethod(method);
		c.setConnectTimeout(10000);
		c.setReadTimeout(timeoutMs);
		c.setUseCaches(false);
		c.setRequestProperty("User-Agent", "PolarClient");
		c.setRequestProperty("Accept", "application/json");
		if (bearer != null) c.setRequestProperty("Authorization", "Bearer " + bearer);
		if (etag != null) c.setRequestProperty("If-None-Match", etag);
		if (body != null) {
			c.setDoOutput(true);
			c.setRequestProperty("Content-Type", "application/json");
			OutputStream out = c.getOutputStream();
			try {
				out.write(body.getBytes(StandardCharsets.UTF_8));
			} finally {
				out.close();
			}
		}
		int status = c.getResponseCode();
		InputStream in = status >= 400 ? c.getErrorStream() : status == 304 || status == 204 ? null : c.getInputStream();
		byte[] bytes = new byte[0];
		if (in != null) {
			try {
				ByteArrayOutputStream b = new ByteArrayOutputStream();
				byte[] buf = new byte[16384];
				int n;
				while ((n = in.read(buf)) > 0) b.write(buf, 0, n);
				bytes = b.toByteArray();
			} finally {
				in.close();
			}
		}
		return new Reply(status, bytes, c.getHeaderField("ETag"));
	}

	// ---------------------------------------------------------------- small helpers

	@SuppressWarnings("deprecation")
	private static JsonObject parse(String body) {
		try {
			JsonElement e = new JsonParser().parse(body == null ? "{}" : body);
			return e.isJsonObject() ? e.getAsJsonObject() : new JsonObject();
		} catch (RuntimeException e) {
			return new JsonObject();
		}
	}

	private static String dashed(String uuid) {
		String u = uuid == null ? "" : uuid.replace("-", "").toLowerCase(Locale.ROOT);
		if (u.length() != 32) return uuid;
		return u.substring(0, 8) + "-" + u.substring(8, 12) + "-" + u.substring(12, 16) + "-" + u.substring(16, 20) + "-" + u.substring(20);
	}

	private static String str(JsonObject o, String key) {
		JsonElement e = o.get(key);
		return e == null || e.isJsonNull() ? "" : e.getAsString();
	}

	private static void sleep(long ms) {
		try {
			Thread.sleep(ms);
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
		}
	}
}
