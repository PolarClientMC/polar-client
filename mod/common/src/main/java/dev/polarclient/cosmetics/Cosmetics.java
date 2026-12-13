package dev.polarclient.cosmetics;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import dev.polarclient.Log;
import dev.polarclient.Polar;
import dev.polarclient.account.LauncherBridge;
import dev.polarclient.platform.Platform;
import dev.polarclient.platform.PolarKey;

import javax.imageio.ImageIO;
import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.Iterator;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Polar cosmetics in game: who around you is on Polar, what they wear, and the files to draw it. Everything goes
 * through the Polar launcher (it signs in to the Polar server and keeps the files), so the game never talks to the
 * internet for this. Each Minecraft version asks this class while drawing players: {@link #capeTexture},
 * {@link #skinTexture}, {@link #models}, {@link #aura} and {@link #badge}.
 */
public final class Cosmetics {
	private static final long STATE_EVERY = 30000, LOOKUP_EVERY = 1000, LOOK_TTL = 60000, EVENTS_EVERY = 3000, FORGET_AFTER = 5000;
	private static final int CAPE_W = 256, CAPE_H = 128; // HD capes: 4x the vanilla 64 x 32
	private static final int CAPE_HD_W = 512, CAPE_HD_H = 256; // a cape's textureHD: 8x
	private static final ExecutorService IO = Executors.newSingleThreadExecutor(r -> {
		Thread t = new Thread(r, "Polar Cosmetics");
		t.setDaemon(true);
		return t;
	});
	/** Downloads and decodes cosmetics, apart from the lookups, at low priority so it never competes with the game. */
	private static final ExecutorService LOADER = Executors.newSingleThreadExecutor(r -> {
		Thread t = new Thread(r, "Polar Cosmetics Loader");
		t.setDaemon(true);
		t.setPriority(Thread.MIN_PRIORITY);
		return t;
	});
	/** At most this many cosmetic textures are made per frame; the rest wait for the next frames. */
	private static final int UPLOADS_PER_FRAME = 2;
	/** Textures of cosmetics nobody has drawn for this long are freed (made again if they come back). */
	private static final long UNUSED_AFTER = 60000;
	private static final java.util.Set<String> QUEUED = ConcurrentHashMap.newKeySet();
	private static final java.util.Set<Asset> LIVE = ConcurrentHashMap.newKeySet();
	private static long budgetAt, nextSweep;
	private static int budget;

	/** What a player wears: slot -> item id and colour. */
	static final class Look {
		final boolean badge;
		final Map<String, String> items = new HashMap<>();
		final Map<String, Integer> colors = new HashMap<>();
		final List<String> tags = new ArrayList<>();
		/** Their Polar skin (the picture's hash), or null; replace: worn even over a skin the game loaded. */
		String skin;
		boolean skinSlim, skinReplace;
		final long at = System.currentTimeMillis();

		Look(boolean badge) {
			this.badge = badge;
		}
	}

	/** A catalogue entry, as far as the game needs it. */
	static final class Item {
		String id, type, model, texture, textureHD, name;
		/** Companions: their effects strip (hearts, Zs, a poof, a sparkle). */
		String fx;
		boolean special, tint;
		int frames = 1, frameTime = 100, defaultColor = 0xFFFFFFFF;
		JsonObject particles;
	}

	/** Downloaded and decoded files for one item, then its game textures (made on the render thread). */
	static final class Asset {
		volatile boolean ready, failed;
		CosmeticModel model;
		Aura.Settings aura;
		int w, h, frames = 1, frameTime = 100;
		int[][] pixels, glowPixels;
		/** One game texture per animation frame, each uploaded once (re-uploading a frame every few frames caused hitches). */
		Object[] textures, glowTextures;
		/** The frame drawn last (its glow goes with it); when its textures were last used. */
		int shown;
		volatile long usedAt;
		/** Wings only: particles that drift off the wings (the same rules as auras). */
		Aura.Settings trail;
		int trailW, trailH;
		int[] trailPixels;
		Object trailTexture;
		/** Companions only: the effects strip (four 16 x 16 sprites side by side). */
		int fxW, fxH;
		int[] fxPixels;
		Object fxTexture;
	}

	/** A Polar skin picture, made ready for the game (64 x 64, like the game's own skins). */
	static final class Skin {
		volatile boolean ready;
		int[] pixels;
		Object texture;
		/** 8x8 face with the hat layer on top, for heads in Polar's menus. */
		Object head;
	}

	/** Per-player drawing state: animation clocks and aura particles (render thread only). */
	private static final class Fx {
		final Map<String, Float> phases = new HashMap<>();
		final Aura aura = new Aura();
		final Aura trail = new Aura();
		final CosmeticModel.Motion motion = new CosmeticModel.Motion();
		/** Keyframe playback and springs per slot, for models that have them. */
		final Map<String, Keyframes.Rig> rigs = new HashMap<>();
		final CosmeticModel.Motion keyedMotion = new CosmeticModel.Motion();
		String auraId, trailId;
		long head, body, auraAt, trailAt, seen;
		/** The companion: its state, which one it is, its clock; where its owner is; its hearts, Zs and poofs. */
		Companion.State comp;
		String compId;
		long compAt;
		final Companion.Owner owner = new Companion.Owner();
		final List<double[]> sparks = new ArrayList<>();
		float heartAt = -10, zAt = -10, poofSeen = -10;
		/** The wings' pose, eased towards what the player is doing (0..1 each), and how fast the body turns. */
		float sprint, fold, glide, fly, yawSpeed, lastYaw;
		boolean hasYaw;
	}

	private static volatile boolean signedIn;
	private static volatile String signInError;
	private static volatile Map<String, Item> catalog;
	private static volatile boolean catalogLoading;
	private static final Map<String, Look> LOOKS = new ConcurrentHashMap<>();
	private static final Map<String, Long> ASKED = new ConcurrentHashMap<>();
	private static final Map<String, Asset> ASSETS = new ConcurrentHashMap<>();
	private static final Map<String, Skin> SKINS = new ConcurrentHashMap<>();
	/** Players whose look a Polar menu wants (for their head), asked for outside a world. */
	private static final java.util.Set<String> WANTED = java.util.Collections.newSetFromMap(new ConcurrentHashMap<String, Boolean>());
	private static final Map<String, Fx> FX = new HashMap<>();
	private static long nextState, nextLookup, nextEvents;
	private static volatile boolean stateBusy, lookupBusy, eventsBusy;
	private static volatile String inviteServer, inviteFrom;
	private static volatile long inviteAt;

	private Cosmetics() {
	}

	// ---------------------------------------------------------------- the settings (Polar menu › Polar Cosmetics)

	private static PolarCosmeticsModule module() {
		return Polar.modules() == null ? null : Polar.modules().cosmetics;
	}

	private static boolean on() {
		PolarCosmeticsModule m = module();
		return signedIn && catalog != null && m != null && m.isEnabled();
	}

	private static boolean shows(String uuid) {
		PolarCosmeticsModule m = module();
		if (m == null) return false;
		UUID me = Platform.get() == null ? null : Platform.get().userId();
		return me != null && me.toString().equals(uuid) ? m.showOwn() : m.showOthersNow();
	}

	// ---------------------------------------------------------------- every client tick

	public static void tick() {
		Platform p = Platform.get();
		if (p == null || !LauncherBridge.available()) return;
		long now = System.currentTimeMillis();
		if (now >= nextState && !stateBusy) {
			nextState = now + STATE_EVERY;
			stateBusy = true;
			IO.execute(Cosmetics::refreshState);
		}
		while (p.consumePolarKey(PolarKey.JOIN_INVITE)) joinInvite();
		sweep(p, now);
		if (!signedIn) return;
		if (now >= nextEvents && !eventsBusy) {
			nextEvents = now + EVENTS_EVERY;
			eventsBusy = true;
			IO.execute(Cosmetics::pollEvents);
		}
		if (on() && !p.inWorld() && now >= nextLookup && !lookupBusy) {
			// outside a world: your own look and the heads Polar's menus asked for (friends list, profile cards), so
			// they show Polar skins too
			List<String> ask = new ArrayList<>();
			if (p.userId() != null) WANTED.add(p.userId().toString());
			for (Iterator<String> it = WANTED.iterator(); it.hasNext() && ask.size() < 50; ) {
				String id = it.next();
				it.remove();
				Long at = ASKED.get(id);
				if (at == null || now - at > LOOK_TTL) {
					ASKED.put(id, now);
					ask.add(id);
				}
			}
			if (!ask.isEmpty()) {
				nextLookup = now + LOOKUP_EVERY;
				lookupBusy = true;
				IO.execute(() -> lookup(ask));
			}
		}
		if (!on() || !p.inWorld()) return;
		if (now >= nextLookup && !lookupBusy) {
			nextLookup = now + LOOKUP_EVERY;
			List<String> ask = new ArrayList<>();
			for (UUID id : p.worldPlayerIds()) {
				String key = id.toString();
				Long at = ASKED.get(key);
				if (at == null || now - at > LOOK_TTL) {
					ask.add(key);
					ASKED.put(key, now);
					if (ask.size() >= 200) break;
				}
			}
			if (!ask.isEmpty()) {
				lookupBusy = true;
				IO.execute(() -> lookup(ask));
			}
		}
	}

	private static void refreshState() {
		try {
			JsonObject o = LauncherBridge.polar("GET", "/polar/state", null, 5000);
			signedIn = o.has("signedIn") && o.get("signedIn").getAsBoolean();
			signInError = o.has("error") && !signedIn ? str(o, "error") : null;
			if (signedIn && catalog == null && !catalogLoading) loadCatalog();
		} catch (RuntimeException e) {
			signedIn = false;
		} finally {
			stateBusy = false;
		}
	}

	@SuppressWarnings("deprecation")
	private static void loadCatalog() {
		catalogLoading = true;
		try {
			JsonObject o = new JsonParser().parse(new String(LauncherBridge.polarFile("catalog.json", 15000), StandardCharsets.UTF_8)).getAsJsonObject();
			Map<String, Item> items = new HashMap<>();
			for (JsonElement e : o.getAsJsonArray("items")) {
				JsonObject j = e.getAsJsonObject();
				Item it = new Item();
				it.id = str(j, "id");
				it.type = str(j, "type");
				it.name = j.has("name") ? str(j, "name") : it.id;
				it.special = j.has("special") && j.get("special").getAsBoolean();
				it.tint = j.has("tint") && j.get("tint").getAsBoolean();
				it.model = j.has("model") ? str(j, "model") : null;
				it.texture = j.has("texture") ? str(j, "texture") : null;
				it.textureHD = j.has("textureHD") ? str(j, "textureHD") : null;
				it.frames = j.has("frames") ? j.get("frames").getAsInt() : 1;
				it.frameTime = j.has("frameTime") ? j.get("frameTime").getAsInt() : 100;
				if (j.has("defaultColor")) it.defaultColor = parseColor(str(j, "defaultColor"));
				it.particles = j.has("particles") ? j.getAsJsonObject("particles") : null;
				it.fx = j.has("fx") ? str(j, "fx") : null;
				items.put(it.id, it);
			}
			catalog = Collections.unmodifiableMap(items);
		} catch (RuntimeException e) {
			Log.error("Couldn't load the Polar cosmetics catalogue", e);
		} finally {
			catalogLoading = false;
		}
	}

	private static void lookup(List<String> uuids) {
		try {
			JsonObject body = new JsonObject();
			JsonArray arr = new JsonArray();
			for (String u : uuids) arr.add(new com.google.gson.JsonPrimitive(u));
			body.add("uuids", arr);
			JsonObject o = LauncherBridge.polar("POST", "/polar/players", body.toString(), 15000);
			JsonObject players = o.has("players") ? o.getAsJsonObject("players") : new JsonObject();
			for (String u : uuids) {
				JsonElement e = players.get(u);
				if (e == null || !e.isJsonObject()) {
					LOOKS.remove(u);
					continue;
				}
				JsonObject j = e.getAsJsonObject();
				Look look = new Look(!j.has("badge") || j.get("badge").getAsBoolean());
				if (j.has("tags") && j.get("tags").isJsonArray()) {
					for (JsonElement t : j.getAsJsonArray("tags")) {
						if (t.isJsonPrimitive()) look.tags.add(t.getAsString());
					}
				}
				if (j.has("skin") && j.get("skin").isJsonObject()) {
					JsonObject sk = j.getAsJsonObject("skin");
					String hash = str(sk, "hash");
					if (hash.matches("[0-9a-f]{16}")) {
						look.skin = hash;
						look.skinSlim = sk.has("slim") && sk.get("slim").getAsBoolean();
						look.skinReplace = sk.has("replace") && sk.get("replace").getAsBoolean();
						loadSkin(hash);
					}
				}
				if (j.has("slots") && j.get("slots").isJsonObject()) {
					for (Map.Entry<String, JsonElement> s : j.getAsJsonObject("slots").entrySet()) {
						if (!s.getValue().isJsonObject()) continue;
						JsonObject slot = s.getValue().getAsJsonObject();
						String id = str(slot, "id");
						Item it = catalog == null ? null : catalog.get(id);
						if (it == null) continue;
						look.items.put(s.getKey(), id);
						look.colors.put(s.getKey(), slot.has("color") ? parseColor(str(slot, "color")) : it.defaultColor);
					}
				}
				LOOKS.put(u, look);
			}
		} catch (RuntimeException e) {
			// the launcher went away or isn't signed in: try again on the next round
			for (String u : uuids) ASKED.remove(u);
		} finally {
			lookupBusy = false;
		}
	}

	/** Downloads and decodes an item's files in the background (once). */
	private static void load(Item it) {
		if (ASSETS.containsKey(it.id)) return;
		Asset a = new Asset();
		ASSETS.put(it.id, a);
		try {
			if ("cape".equals(it.type)) {
				a.frames = Math.max(1, it.frames);
				a.frameTime = Math.max(16, it.frameTime);
				if (it.textureHD != null) {
					try { // the 8x texture where there is one, else (or if it fails) the 4x one
						a.pixels = frames(LauncherBridge.polarFile(it.textureHD, 30000), a.frames, CAPE_HD_W, CAPE_HD_H);
						a.w = CAPE_HD_W;
						a.h = CAPE_HD_H;
					} catch (Exception e) {
						a.pixels = null;
					}
				}
				if (a.pixels == null) {
					a.w = CAPE_W;
					a.h = CAPE_H;
					a.pixels = frames(LauncherBridge.polarFile(it.texture, 30000), a.frames, a.w, a.h);
				}
			} else if ("aura".equals(it.type)) {
				a.aura = new Aura.Settings(it.particles);
				BufferedImage img = image(LauncherBridge.polarFile(str(it.particles, "texture"), 30000));
				a.w = img.getWidth();
				a.h = img.getHeight();
				a.pixels = new int[][] {img.getRGB(0, 0, a.w, a.h, null, 0, a.w)};
			} else if (it.model != null) {
				@SuppressWarnings("deprecation")
				JsonObject m = new JsonParser().parse(new String(LauncherBridge.polarFile(it.model, 30000), StandardCharsets.UTF_8)).getAsJsonObject();
				a.model = new CosmeticModel(m);
				a.frames = a.model.frames;
				a.frameTime = a.model.frameTime;
				a.w = a.model.texW;
				a.h = a.model.texH;
				a.pixels = frames(LauncherBridge.polarFile(str(m, "texture"), 30000), a.frames, a.w, a.h);
				if (a.model.glow) a.glowPixels = frames(LauncherBridge.polarFile(str(m, "glow"), 30000), a.frames, a.w, a.h);
				if ("companion".equals(it.type) && it.fx != null) {
					try { // its hearts and Zs: nice to have, never a reason to leave the companion out
						BufferedImage img = image(LauncherBridge.polarFile(it.fx, 30000));
						a.fxW = img.getWidth();
						a.fxH = img.getHeight();
						a.fxPixels = img.getRGB(0, 0, a.fxW, a.fxH, null, 0, a.fxW);
					} catch (Exception e) {
						a.fxPixels = null;
					}
				}
				if ("wings".equals(it.type) && it.particles != null && it.particles.has("texture")) {
					a.trail = new Aura.Settings(it.particles);
					BufferedImage img = image(LauncherBridge.polarFile(str(it.particles, "texture"), 30000));
					a.trailW = img.getWidth();
					a.trailH = img.getHeight();
					a.trailPixels = img.getRGB(0, 0, a.trailW, a.trailH, null, 0, a.trailW);
				}
			} else {
				a.failed = true;
				return;
			}
			a.ready = true;
		} catch (RuntimeException e) {
			a.failed = true;
			Log.error("Couldn't load the Polar cosmetic " + it.id, e);
		}
	}

	/** Downloads and prepares a Polar skin in the background (once). */
	private static void loadSkin(String hash) {
		if (SKINS.containsKey(hash)) return;
		Skin sk = new Skin();
		SKINS.put(hash, sk);
		try {
			BufferedImage img = image(LauncherBridge.polarFile("skins/" + hash + ".png", 15000));
			if (img.getWidth() != 64 || (img.getHeight() != 64 && img.getHeight() != 32)) return;
			sk.pixels = skinPixels(img.getRGB(0, 0, 64, img.getHeight(), null, 0, 64), img.getHeight() == 32);
			sk.ready = true;
		} catch (RuntimeException e) {
			Log.error("Couldn't load a Polar skin", e);
		}
	}

	/**
	 * A skin's pixels as the game prepares a downloaded skin: an old 64 x 32 skin is turned into 64 x 64 (the left arm and
	 * leg copied from the right ones), and the base layer is made opaque so only the outer layer can be see-through.
	 */
	static int[] skinPixels(int[] src, boolean legacy) {
		int[] px = new int[64 * 64];
		System.arraycopy(src, 0, px, 0, Math.min(src.length, px.length));
		if (legacy) {
			for (int i = 64 * 32; i < px.length; i++) px[i] = 0;
			int[][] copies = {
				{4, 16, 16, 32, 4, 4}, {8, 16, 16, 32, 4, 4}, {0, 20, 24, 32, 4, 12}, {4, 20, 16, 32, 4, 12},
				{8, 20, 8, 32, 4, 12}, {12, 20, 16, 32, 4, 12}, {44, 16, -8, 32, 4, 4}, {48, 16, -8, 32, 4, 4},
				{40, 20, 0, 32, 4, 12}, {44, 20, -8, 32, 4, 12}, {48, 20, -16, 32, 4, 12}, {52, 20, -8, 32, 4, 12},
			};
			for (int[] c : copies) {
				for (int j = 0; j < c[5]; j++) {
					for (int i = 0; i < c[4]; i++) {
						px[(c[1] + c[3] + j) * 64 + c[0] + c[2] + (c[4] - 1 - i)] = px[(c[1] + j) * 64 + c[0] + i];
					}
				}
			}
		}
		opaque(px, 0, 0, 32, 16);
		if (legacy) notchHack(px, 32, 0, 64, 32);
		opaque(px, 0, 16, 64, 32);
		opaque(px, 16, 48, 48, 64);
		return px;
	}

	private static void opaque(int[] px, int x0, int y0, int x1, int y1) {
		for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) px[y * 64 + x] |= 0xFF000000;
	}

	/** Old skins filled the hat layer with a solid colour: if nothing in it is see-through, it's hidden. */
	private static void notchHack(int[] px, int x0, int y0, int x1, int y1) {
		for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) if ((px[y * 64 + x] >>> 24) < 128) return;
		for (int y = y0; y < y1; y++) for (int x = x0; x < x1; x++) px[y * 64 + x] &= 0x00FFFFFF;
	}

	private static BufferedImage image(byte[] png) {
		try {
			BufferedImage img = ImageIO.read(new ByteArrayInputStream(png));
			if (img == null) throw new IllegalStateException("not an image");
			return img;
		} catch (java.io.IOException e) {
			throw new IllegalStateException(e);
		}
	}

	/** Splits a strip of frames (stacked top to bottom) into ARGB pixel arrays of w x h. */
	private static int[][] frames(byte[] png, int frames, int w, int h) {
		BufferedImage img = image(png);
		int fh = img.getHeight() / frames;
		int[][] out = new int[frames][];
		for (int f = 0; f < frames; f++) {
			int[] px = img.getRGB(0, f * fh, Math.min(w, img.getWidth()), Math.min(h, fh), null, 0, Math.min(w, img.getWidth()));
			if (img.getWidth() != w || fh != h) { // not the expected size: copy into place
				int[] fit = new int[w * h];
				int sw = Math.min(w, img.getWidth()), sh = Math.min(h, fh);
				for (int y = 0; y < sh; y++) System.arraycopy(px, y * sw, fit, y * w, sw);
				px = fit;
			}
			out[f] = px;
		}
		return out;
	}

	// ---------------------------------------------------------------- friends: invites and requests

	private static void pollEvents() {
		try {
			JsonObject o = LauncherBridge.polar("GET", "/polar/events", null, 5000);
			if (!o.has("events")) return;
			for (JsonElement e : o.getAsJsonArray("events")) {
				if (!e.isJsonObject()) continue;
				JsonObject ev = e.getAsJsonObject();
				String type = str(ev, "type");
				dev.polarclient.social.PolarSocial.onEvent(ev);
				if (dev.polarclient.social.PolarSocial.fromMuted(ev)) continue; // muted: no chat line either
				String from = ev.has("from") && ev.get("from").isJsonObject() ? str(ev.getAsJsonObject("from"), "name") : "A friend";
				if ("invite".equals(type)) {
					inviteServer = str(ev, "server");
					inviteFrom = from;
					inviteAt = System.currentTimeMillis();
					String key = Platform.get().polarKeyName(PolarKey.JOIN_INVITE);
					say("§b" + from + "§r invited you to §e" + inviteServer + "§r." + (key == null ? " Join it from the Polar launcher." : " Press §a" + key + "§r to join."));
				} else if ("friends".equals(type)) {
					String ev2 = str(ev, "event");
					if ("request".equals(ev2)) {
						String fk = Platform.get().polarKeyName(PolarKey.FRIENDS);
						say("§b" + from + "§r wants to be your friend." + (fk == null ? " Accept it in the Polar launcher (Friends)." : " Press §a" + fk + "§r to accept."));
					}
					else if ("accepted".equals(ev2)) say("§b" + from + "§r accepted your friend request.");
				}
			}
		} catch (RuntimeException ignored) {
			// try again next time
		} finally {
			eventsBusy = false;
		}
	}

	private static void say(final String text) {
		final Platform p = Platform.get();
		if (p != null) p.execute(() -> p.chatLine("§3[Polar]§r " + text));
	}

	private static void joinInvite() {
		String server = inviteServer;
		if (server == null || server.isEmpty() || System.currentTimeMillis() - inviteAt > 5 * 60000) return;
		inviteServer = null;
		Platform p = Platform.get();
		if (p.inWorld() && server.equalsIgnoreCase(String.valueOf(p.serverAddress()))) return;
		p.joinServer(server);
	}

	// ---------------------------------------------------------------- drawing (render thread)

	private static Look look(UUID uuid) {
		if (uuid == null || !on()) return null;
		String key = uuid.toString();
		Look preview = PREVIEW;
		if (preview != null && Platform.get() != null && key.equals(String.valueOf(Platform.get().userId()))) return preview;
		if (!shows(key)) return null;
		return LOOKS.get(key);
	}

	// ---------------------------------------------------------------- the wardrobe in game

	/** What you see on yourself while the wardrobe or outfit wheel is open (tried on, not saved), or null. */
	private static volatile Look PREVIEW;

	/** One catalogue entry for the wardrobe. */
	public static final class Entry {
		public final String id, type, name;
		public final boolean special, tint;

		Entry(Item it) {
			id = it.id;
			type = it.type;
			name = it.name;
			special = it.special;
			tint = it.tint;
		}
	}

	/** Every cosmetic, in catalogue order; empty until the launcher has sent the catalogue. */
	public static List<Entry> entries() {
		Map<String, Item> c = catalog;
		if (c == null) return Collections.emptyList();
		if (c == entriesOf) return entries;
		List<Entry> out = new ArrayList<>();
		for (Item it : c.values()) out.add(new Entry(it));
		out.sort((a, b) -> a.name.compareToIgnoreCase(b.name));
		entries = Collections.unmodifiableList(out);
		entriesOf = c;
		return entries;
	}

	// the sorted list is built once per catalogue, not every frame
	private static volatile List<Entry> entries = Collections.emptyList();
	private static volatile Map<String, Item> entriesOf;

	public static boolean catalogReady() {
		return catalog != null;
	}

	public static boolean signedIn() {
		return signedIn;
	}

	/** Why signing in to Polar failed, when the game signs in itself (no Polar launcher); null otherwise. */
	public static String signInError() {
		return signInError;
	}

	/** Shows these items (slot to id) on you until {@link #endPreview}; loads their files. */
	public static void preview(Map<String, String> slots) {
		Map<String, Item> c = catalog;
		if (c == null) return;
		Look look = new Look(true);
		for (Map.Entry<String, String> e : slots.entrySet()) {
			Item it = c.get(e.getValue());
			if (it == null) continue;
			look.items.put(e.getKey(), it.id);
			look.colors.put(e.getKey(), it.defaultColor);
			requestLoad(it.id);
		}
		UUID me = Platform.get() == null ? null : Platform.get().userId();
		Look mine = me == null ? null : LOOKS.get(me.toString());
		if (mine != null) look.tags.addAll(mine.tags);
		PREVIEW = look;
	}

	public static void endPreview() {
		PREVIEW = null;
	}

	/** After you saved a new look: ask the server again so you (and the game) see it. */
	public static void refreshMine() {
		UUID me = Platform.get() == null ? null : Platform.get().userId();
		if (me != null) {
			ASKED.remove(me.toString());
			nextLookup = 0;
		}
	}

	private static Asset asset(Look look, String slot) {
		String id = look.items.get(slot);
		if (id == null) return null;
		Asset a = ASSETS.get(id);
		if (a == null) requestLoad(id); // the first time someone wearing it is drawn
		return a != null && a.ready ? a : null;
	}

	/** Downloads and decodes an item in the background, once. */
	private static void requestLoad(String id) {
		Map<String, Item> c = catalog;
		final Item it = c == null ? null : c.get(id);
		if (it != null && !ASSETS.containsKey(id) && QUEUED.add(id)) LOADER.execute(() -> load(it));
	}

	/** Whether the Polar badge goes next to this player's name. */
	public static boolean badge(UUID uuid) {
		PolarCosmeticsModule m = module();
		if (uuid == null || m == null || !m.isEnabled() || !m.showBadges() || !signedIn) return false;
		Look l = LOOKS.get(uuid.toString());
		return l != null && l.badge;
	}

	/** Code-only name tags for this player (right side of name), or empty if none/hidden. */
	public static List<String> tags(UUID uuid) {
		PolarCosmeticsModule m = module();
		if (uuid == null || m == null || !m.isEnabled() || !signedIn) return Collections.emptyList();
		Look l = LOOKS.get(uuid.toString());
		return l == null || l.tags.isEmpty() ? Collections.emptyList() : l.tags;
	}

	/** The texture to use as this player's cape (the game's own cape is replaced), or null. */
	public static Object capeTexture(UUID uuid) {
		try {
			return capeTexture0(uuid);
		} catch (RuntimeException e) {
			failed(e);
			return null;
		}
	}

	private static Object capeTexture0(UUID uuid) {
		Look l = look(uuid);
		Asset a = l == null ? null : asset(l, "cape");
		return a == null ? null : texture(a, "cape");
	}

	/**
	 * The texture to draw this player's skin with, or null to keep the game's. current is the game's skin texture id
	 * (namespace:path): offline profiles always wear their Polar skin; Microsoft accounts only when the game is showing
	 * a default skin (Steve, Alex and the others) because it couldn't load theirs.
	 */
	public static Object skinTexture(UUID uuid, String current) {
		try {
			return skinTexture0(uuid, current);
		} catch (RuntimeException e) {
			failed(e);
			return null;
		}
	}

	/**
	 * An 8x8 texture of the player's Polar face (hat layer on top) for heads in Polar's menus, or null. Only for
	 * offline profiles: Microsoft accounts show their real skin there.
	 */
	public static Object headTexture(UUID uuid) {
		try {
			return headTexture0(uuid);
		} catch (RuntimeException e) {
			failed(e);
			return null;
		}
	}

	private static Object headTexture0(UUID uuid) {
		PolarCosmeticsModule m = module();
		if (uuid == null || !signedIn || m == null || !m.isEnabled()) return null;
		Look l = LOOKS.get(uuid.toString());
		if (l == null && WANTED.size() < 200) WANTED.add(uuid.toString()); // looked up on the next tick outside a world
		if (l == null || l.skin == null || !l.skinReplace) return null;
		Skin sk = SKINS.get(l.skin);
		if (sk == null || !sk.ready || sk.pixels == null || sk.pixels.length < 64 * 16) return null;
		if (sk.head == null) {
			Platform p = Platform.get();
			if (p == null) return null;
			int[] face = new int[64];
			for (int y = 0; y < 8; y++)
				for (int x = 0; x < 8; x++)
					face[y * 8 + x] = over(sk.pixels[(8 + y) * 64 + 40 + x], sk.pixels[(8 + y) * 64 + 8 + x] | 0xFF000000);
			sk.head = p.createTexture("head", 8, 8);
			p.uploadTexture(sk.head, face);
		}
		return sk.head;
	}

	/** ARGB colour top drawn over an opaque bottom. */
	private static int over(int top, int bottom) {
		int a = top >>> 24;
		if (a == 0) return bottom;
		if (a == 255) return top;
		int r = (((top >> 16) & 255) * a + ((bottom >> 16) & 255) * (255 - a)) / 255;
		int g = (((top >> 8) & 255) * a + ((bottom >> 8) & 255) * (255 - a)) / 255;
		int b = ((top & 255) * a + (bottom & 255) * (255 - a)) / 255;
		return 0xFF000000 | r << 16 | g << 8 | b;
	}

	/** Whether the Polar skin {@link #skinTexture} gave has slim arms. */
	public static boolean skinSlim(UUID uuid) {
		Look l = uuid == null ? null : LOOKS.get(uuid.toString());
		return l != null && l.skinSlim;
	}

	private static Object skinTexture0(UUID uuid, String current) {
		PolarCosmeticsModule m = module();
		if (uuid == null || !signedIn || m == null || !m.isEnabled()) return null;
		Look l = LOOKS.get(uuid.toString());
		if (l == null || l.skin == null || !(l.skinReplace || defaultSkin(current))) return null;
		Skin sk = SKINS.get(l.skin);
		if (sk == null || !sk.ready) return null;
		if (sk.texture == null) {
			Platform p = Platform.get();
			if (p == null) return null;
			sk.texture = p.createTexture("skin", 64, 64);
			p.uploadTexture(sk.texture, sk.pixels);
		}
		return sk.texture;
	}

	/** The game's built-in skins live in textures/entity/; downloaded ones in skins/. */
	static boolean defaultSkin(String id) {
		if (id == null || id.isEmpty()) return true;
		String s = id.toLowerCase(Locale.ROOT);
		return (s.startsWith("minecraft:") || !s.contains(":")) && s.contains("entity/");
	}

	/**
	 * The model cosmetics on the head (head = true) or body: quads in the space of that body part (after its own
	 * pivot and rotation, as Minecraft's model parts are drawn), one batch per texture and kind of drawing.
	 * moving: 0 standing .. 1 walking or running.
	 */
	public static List<RenderBatch> models(UUID uuid, boolean head, float moving) {
		return models(uuid, head, WingPose.walking(moving));
	}

	/** The same, with what the player is doing, so wings can react (sprint, sneak, glide, fly, turn). */
	public static List<RenderBatch> models(UUID uuid, boolean head, WingPose pose) {
		try {
			return models0(uuid, head, pose == null ? WingPose.walking(0) : pose);
		} catch (RuntimeException e) {
			failed(e);
			return Collections.emptyList();
		}
	}

	/** Beyond this distance (blocks) other players' wings hold still. */
	private static final double STILL_BEYOND = 32;
	/**
	 * Beyond this distance (blocks) other players' 3D cosmetics and auras aren't drawn: they're a few pixels there, and a
	 * crowded lobby or KoTH hill full of wings cost frames for nothing. Capes stay (the game draws those anyway).
	 */
	private static final double HIDE_BEYOND = 64;
	/** Wing particle trails only this close: specks further away cost the same to simulate. */
	private static final double TRAIL_WITHIN = 32;
	private static final String[] MODEL_SLOTS = {"wings", "head", "back"};

	/** Squared distance from you to a point, or 0 when it can't be told (then everything is drawn). */
	private static double distSqToYou(double x, double y, double z) {
		Platform p = Platform.get();
		if (p == null || !p.inWorld()) return 0;
		try {
			double dx = x - p.playerX(), dy = y - p.playerY(), dz = z - p.playerZ();
			return dx * dx + dy * dy + dz * dz;
		} catch (RuntimeException e) {
			return 0;
		}
	}

	private static List<RenderBatch> models0(UUID uuid, boolean head, WingPose pose) {
		if (pose.distanceSq > HIDE_BEYOND * HIDE_BEYOND) return Collections.emptyList();
		Look l = look(uuid);
		if (l == null) return Collections.emptyList();
		Fx fx = fx(uuid);
		long now = System.currentTimeMillis();
		long last = head ? fx.head : fx.body;
		float dt = last == 0 ? 0 : Math.min(0.1f, (now - last) / 1000f);
		if (head) fx.head = now;
		else fx.body = now;
		float moving = Math.max(0, Math.min(1, pose.moving));
		List<RenderBatch> out = new ArrayList<>(4);
		for (String slot : MODEL_SLOTS) {
			Asset a = asset(l, slot);
			if (a == null || a.model == null || a.model.head != head) continue;
			boolean wings = "wings".equals(slot);
			if (wings && pose.elytra) continue;
			Object tex = texture(a, slot);
			if (tex == null) continue;
			RenderBatch base = new RenderBatch(tex, a.model.translucent ? RenderBatch.TRANSLUCENT : RenderBatch.CUTOUT);
			Object glowTex = glowTexture(a);
			RenderBatch glow = glowTex != null ? new RenderBatch(glowTex, RenderBatch.GLOW) : null;
			Integer c = l.colors.get(slot);
			CosmeticModel.Motion motion = CosmeticModel.Motion.NONE;
			float slotDt = dt, slotMoving = moving;
			if (wings) {
				motion = wingMotion(fx, pose, dt);
				if (pose.flying || pose.gliding) slotMoving = 1;
				if (pose.distanceSq > STILL_BEYOND * STILL_BEYOND) slotDt = 0;
			}
			Map<String, float[]> keyed = null;
			if (a.model.rigged()) {
				String id = l.items.get(slot);
				Keyframes.Rig rig = fx.rigs.get(slot);
				if (rig == null || !id.equals(rig.item)) {
					fx.rigs.put(slot, rig = new Keyframes.Rig());
					rig.item = id;
				}
				PolarCosmeticsModule mod = module();
				boolean hold = pose.distanceSq > STILL_BEYOND * STILL_BEYOND || (wings && mod != null && !mod.animateWings());
				keyed = new HashMap<>();
				Keyframes.play(a.model.clips, a.model.springs, rig, pose, hold ? 0 : dt, keyed);
				if (wings && !a.model.clips.isEmpty()) {
					// the clips already fold, glide and fly: keep only the size (and the turn lag, if nothing swings)
					CosmeticModel.Motion km = fx.keyedMotion;
					km.scale = motion.scale;
					km.lag = a.model.springs.isEmpty() ? motion.lag : 0;
					motion = km;
				}
			}
			a.model.emit(fx.phases, slotDt, slotMoving, now, c == null ? 0xFFFFFFFF : c, base, glow, motion, keyed);
			out.add(base);
			if (glow != null && glow.count > 0) out.add(glow);
		}
		return out;
	}

	/** How quickly the wings follow a change of what the player is doing (seconds). */
	private static final float EASE = 0.18f, TURN_EASE = 0.12f;

	/**
	 * Works out this frame's wing motion for a player: eases towards the pose that fits what they are doing, so a
	 * sneak folds the wings in over a fifth of a second instead of snapping.
	 */
	private static CosmeticModel.Motion wingMotion(Fx fx, WingPose p, float dt) {
		PolarCosmeticsModule m = module();
		float k = dt <= 0 ? 0 : 1 - (float) Math.exp(-dt / EASE);
		boolean tucked = p.sneaking || p.swimming || p.riding || p.sleeping;
		boolean flying = p.flying || p.gliding;
		boolean falling = !p.onGround && !flying && !p.swimming && !p.riding;
		fx.sprint += ((p.sprinting && !tucked ? 1 : 0) - fx.sprint) * k;
		fx.fold += ((tucked ? 1 : 0) - fx.fold) * k;
		fx.glide += ((falling ? 1 : 0) - fx.glide) * k;
		fx.fly += ((flying ? 1 : 0) - fx.fly) * k;
		if (fx.hasYaw && dt > 0) {
			float turn = p.bodyYaw - fx.lastYaw;
			turn -= 360 * Math.round(turn / 360);
			float speed = Math.max(-720, Math.min(720, turn / dt));
			fx.yawSpeed += (speed - fx.yawSpeed) * (1 - (float) Math.exp(-dt / TURN_EASE));
		}
		fx.lastYaw = p.bodyYaw;
		fx.hasYaw = true;
		CosmeticModel.Motion mo = fx.motion;
		mo.amp = (1 + 0.3f * fx.sprint + 0.45f * fx.fly) * (1 - 0.8f * fx.fold) * (1 - 0.5f * fx.glide);
		mo.speed = (1 + 0.35f * fx.sprint + 0.6f * fx.fly) * (1 - 0.35f * fx.fold) * (1 - 0.3f * fx.glide);
		mo.fold = fx.fold;
		mo.glide = fx.glide * (1 - fx.fly);
		// a turn of the body leaves the wings trailing a little behind it
		mo.lag = Math.max(-14, Math.min(14, -fx.yawSpeed * 0.05f));
		mo.scale = m == null ? 1 : m.wingScale();
		if (m != null && !m.animateWings()) {
			mo.amp = 0;
			mo.lag = 0;
		}
		return mo;
	}

	/**
	 * Aura sprites around this player, relative to (x, y, z): the player's position as drawn this frame (feet). The
	 * renderer draws them from there without the player's turning. camYaw/camPitch: the camera's angles in degrees.
	 */
	public static List<RenderBatch> aura(UUID uuid, double x, double y, double z, float camYaw, float camPitch) {
		try {
			return aura0(uuid, x, y, z, camYaw, camPitch);
		} catch (RuntimeException e) {
			failed(e);
			return Collections.emptyList();
		}
	}

	private static List<RenderBatch> aura0(UUID uuid, double x, double y, double z, float camYaw, float camPitch) {
		Look l = look(uuid);
		PolarCosmeticsModule m = module();
		if (l == null || m == null) return Collections.emptyList();
		double d2 = distSqToYou(x, y, z);
		if (d2 > HIDE_BEYOND * HIDE_BEYOND) return Collections.emptyList();
		List<RenderBatch> trail = d2 > TRAIL_WITHIN * TRAIL_WITHIN ? Collections.<RenderBatch>emptyList() : trail(l, m, uuid, x, y, z, camYaw, camPitch);
		List<RenderBatch> aura = m.showAuras() ? auraOnly(l, uuid, x, y, z, camYaw, camPitch) : Collections.<RenderBatch>emptyList();
		List<RenderBatch> pet = m.showCompanions() && d2 <= COMPANION_WITHIN * COMPANION_WITHIN ? companion(l, uuid, x, y, z, camYaw, camPitch)
				: Collections.<RenderBatch>emptyList();
		if (trail.isEmpty() && pet.isEmpty()) return aura;
		if (aura.isEmpty() && pet.isEmpty()) return trail;
		List<RenderBatch> all = new ArrayList<>(aura);
		all.addAll(trail);
		all.addAll(pet);
		return all;
	}

	// ---------------------------------------------------------------- companions

	/** Companions further than this from you (blocks) aren't simulated or drawn. */
	private static final double COMPANION_WITHIN = 48;
	private static final Companion.World WORLD = (bx, by, bz) -> {
		Platform p = Platform.get();
		return p != null && p.solidBlock(bx, by, bz);
	};

	/**
	 * A player's companion, simulated from where they are (x, y, z: their feet as drawn this frame) and drawn where it
	 * is in the world, relative to them: the model, its glow, and its hearts, Zs and poofs.
	 */
	private static List<RenderBatch> companion(Look l, UUID uuid, double x, double y, double z, float camYaw, float camPitch) {
		Asset a = asset(l, "companion");
		if (a == null || a.model == null || a.model.companion == null) return Collections.emptyList();
		Object tex = texture(a, "companion");
		if (tex == null) return Collections.emptyList();
		Platform p = Platform.get();
		Fx fx = fx(uuid);
		String id = l.items.get("companion");
		long now = System.nanoTime();
		float dt = fx.compAt == 0 ? 0 : Math.min(0.25f, (now - fx.compAt) / 1e9f);
		fx.compAt = now;
		Companion.Config cfg = a.model.companion;
		Companion.Owner o = fx.owner;
		o.x = x;
		o.y = y;
		o.z = z;
		float[] st = p == null ? null : p.playerState(uuid);
		if (st != null) {
			o.yaw = st[0];
			o.sneaking = st[1] > 0;
			o.onGround = st[2] > 0;
		}
		if (fx.comp == null || !id.equals(fx.compId)) {
			fx.comp = Companion.create(cfg, o, WORLD);
			fx.compId = id;
			fx.sparks.clear();
			fx.poofSeen = fx.comp.poof;
		} else {
			Companion.step(fx.comp, cfg, o, dt, WORLD);
		}
		Companion.State c = fx.comp;
		Keyframes.Rig rig = fx.rigs.get("companion");
		if (rig == null || !id.equals(rig.item)) {
			fx.rigs.put("companion", rig = new Keyframes.Rig());
			rig.item = id;
		}
		Map<String, float[]> keyed = new HashMap<>();
		Keyframes.play(a.model.clips, a.model.springs, rig, Companion.pose(c, cfg), dt, keyed);
		float[] head = keyed.get(cfg.head);
		if (head == null) keyed.put(cfg.head, head = Keyframes.base());
		head[0] += c.headPitch;
		head[1] += c.headYaw;
		// the same placing as a player's body: turned to its yaw, model space flipped to the world's, feet on the ground
		float yaw = (float) Math.toRadians(c.yaw + Companion.spinAngle(c));
		float[] at = Mat4.mul(Mat4.translate((float) (c.x - x), (float) (c.y - y), (float) (c.z - z)), Mat4.rotY((float) Math.PI - yaw));
		at = Mat4.mul(at, Mat4.scale(-cfg.scale, -cfg.scale, cfg.scale));
		at = Mat4.mul(at, Mat4.translate(0, -1.5f, 0));
		RenderBatch base = new RenderBatch(tex, a.model.translucent ? RenderBatch.TRANSLUCENT : RenderBatch.CUTOUT);
		Object glowTex = glowTexture(a);
		RenderBatch glow = glowTex != null ? new RenderBatch(glowTex, RenderBatch.GLOW) : null;
		a.model.emit(at, fx.phases, dt, 0, System.currentTimeMillis(), 0xFFFFFFFF, base, glow, CosmeticModel.Motion.NONE, keyed);
		List<RenderBatch> out = new ArrayList<>(3);
		out.add(base);
		if (glow != null && glow.count > 0) out.add(glow);
		RenderBatch sparks = sparks(a, fx, c, dt, x, y, z, camYaw, camPitch);
		if (sparks != null) out.add(sparks);
		return out;
	}

	/** Hearts when it's happy, Zs while it sleeps, a puff when it pops back to you: world-space sprites facing you. */
	private static RenderBatch sparks(Asset a, Fx fx, Companion.State c, float dt, double ox, double oy, double oz, float camYaw, float camPitch) {
		Platform p = Platform.get();
		if (a.fxPixels == null || p == null) return null;
		if (a.fxTexture == null) {
			if (!spend()) return null;
			a.fxTexture = p.createTexture("cosmetic_fx", a.fxW, a.fxH);
			p.uploadTexture(a.fxTexture, a.fxPixels);
		}
		java.util.Random r = java.util.concurrent.ThreadLocalRandom.current();
		List<double[]> s = fx.sparks; // {sprite, x, y, z, vx, vy, vz, age, life, size}
		if (c.happy > 0 && c.time - fx.heartAt > 0.22f) {
			fx.heartAt = c.time;
			s.add(new double[] {0, c.x + (r.nextDouble() - 0.5) * 0.4, c.y + 0.7, c.z + (r.nextDouble() - 0.5) * 0.4, 0, 0.9, 0, 0, 1.1, 0.12});
		}
		if (c.sleep > 0.9f && c.time - fx.zAt > 1.1f) {
			fx.zAt = c.time;
			s.add(new double[] {1, c.x + 0.15, c.y + 0.5, c.z, 0.12, 0.35, 0, 0, 1.8, 0.09});
		}
		if (c.poof != fx.poofSeen) {
			fx.poofSeen = c.poof;
			for (int i = 0; i < 10; i++) {
				double ang = r.nextDouble() * Math.PI * 2;
				s.add(new double[] {2, c.x, c.y + 0.3 + r.nextDouble() * 0.4, c.z, Math.cos(ang) * 0.8, 0.3, Math.sin(ang) * 0.8, 0, 0.6, 0.16});
			}
		}
		for (Iterator<double[]> it = s.iterator(); it.hasNext(); ) {
			double[] q = it.next();
			q[7] += dt;
			if (q[7] >= q[8]) {
				it.remove();
				continue;
			}
			q[1] += q[4] * dt;
			q[2] += q[5] * dt;
			q[3] += q[6] * dt;
		}
		if (s.isEmpty()) return null;
		double yaw = Math.toRadians(camYaw), pitch = Math.toRadians(camPitch);
		float rx = (float) -Math.cos(yaw), rz = (float) -Math.sin(yaw);
		float fx0 = (float) (-Math.sin(yaw) * Math.cos(pitch)), fy0 = (float) -Math.sin(pitch), fz0 = (float) (Math.cos(yaw) * Math.cos(pitch));
		float ux = -rz * fy0, uy = rz * fx0 - rx * fz0, uz = rx * fy0;
		RenderBatch b = new RenderBatch(a.fxTexture, RenderBatch.TRANSLUCENT_BOTH);
		float[][] corners = {{-1, 1}, {1, 1}, {1, -1}, {-1, -1}};
		for (double[] q : s) {
			float t = (float) (q[7] / q[8]);
			float alpha = Math.min(1, t * 6) * Math.min(1, (1 - t) * 3);
			float size = (float) q[9] * (q[0] == 2 ? 1 + t : 1);
			float u0 = (float) q[0] / 4f, u1 = u0 + 0.25f;
			float[] us = {u0, u1, u1, u0}, vs = {0, 0, 1, 1};
			float px = (float) (q[1] - ox), py = (float) (q[2] - oy), pz = (float) (q[3] - oz);
			int color = Math.round(alpha * 255) << 24 | 0xFFFFFF;
			for (int k = 0; k < 4; k++) {
				float dx = corners[k][0] * size, dy = corners[k][1] * size;
				b.vertex(px + rx * dx + ux * dy, py + uy * dy, pz + rz * dx + uz * dy, us[k], vs[k], 0, 1, 0, color);
			}
		}
		return b.count > 0 ? b : null;
	}

	/** Particles that drift off a player's wings (only wings that have them, and only with Wing particles on). */
	private static List<RenderBatch> trail(Look l, PolarCosmeticsModule m, UUID uuid, double x, double y, double z, float camYaw, float camPitch) {
		if (!m.wingParticles()) return Collections.emptyList();
		Asset a = asset(l, "wings");
		if (a == null || a.trail == null || a.trailPixels == null) return Collections.emptyList();
		Platform p = Platform.get();
		if (p == null) return Collections.emptyList();
		if (a.trailTexture == null) {
			a.trailTexture = p.createTexture("cosmetic_trail", a.trailW, a.trailH);
			p.uploadTexture(a.trailTexture, a.trailPixels);
		}
		Fx fx = fx(uuid);
		String id = l.items.get("wings");
		if (!id.equals(fx.trailId)) {
			fx.trailId = id;
			fx.trailAt = 0;
		}
		long now = System.nanoTime();
		float dt = fx.trailAt == 0 ? 0 : Math.min(0.1f, (now - fx.trailAt) / 1e9f);
		fx.trailAt = now;
		fx.trail.step(a.trail, dt, x, y, z);
		return batches(fx.trail, a.trail, a.trailTexture, x, y, z, camYaw, camPitch);
	}

	private static List<RenderBatch> auraOnly(Look l, UUID uuid, double x, double y, double z, float camYaw, float camPitch) {
		Asset a = asset(l, "aura");
		if (a == null || a.aura == null) return Collections.emptyList();
		Object tex = texture(a, "aura");
		if (tex == null) return Collections.emptyList();
		Fx fx = fx(uuid);
		String id = l.items.get("aura");
		if (!id.equals(fx.auraId)) {
			fx.auraId = id;
			fx.auraAt = 0;
		}
		long now = System.nanoTime();
		float dt = fx.auraAt == 0 ? 0 : Math.min(0.1f, (now - fx.auraAt) / 1e9f);
		fx.auraAt = now;
		fx.aura.step(a.aura, dt, x, y, z);
		return batches(fx.aura, a.aura, tex, x, y, z, camYaw, camPitch);
	}

	/** An aura's sprites: one batch for its glowing layers, one for the rest. */
	private static List<RenderBatch> batches(Aura aura, Aura.Settings s, Object tex, double x, double y, double z, float camYaw, float camPitch) {
		RenderBatch glow = s.any(true) ? new RenderBatch(tex, RenderBatch.GLOW) : null;
		RenderBatch other = s.any(false) ? new RenderBatch(tex, RenderBatch.TRANSLUCENT_BOTH) : null;
		aura.emit(s, x, y, z, camYaw, camPitch, glow, other);
		List<RenderBatch> out = new ArrayList<>(2);
		if (other != null && other.count > 0) out.add(other);
		if (glow != null && glow.count > 0) out.add(glow);
		return out;
	}

	private static Fx fx(UUID uuid) {
		String key = uuid.toString();
		Fx fx = FX.get(key);
		long now = System.currentTimeMillis();
		if (fx == null) {
			if (FX.size() > 200) forget(now);
			FX.put(key, fx = new Fx());
		}
		fx.seen = now;
		return fx;
	}

	private static void forget(long now) {
		for (Iterator<Map.Entry<String, Fx>> it = FX.entrySet().iterator(); it.hasNext();) {
			if (now - it.next().getValue().seen > FORGET_AFTER) it.remove();
		}
	}

	/**
	 * The game texture for an asset's current animation frame. Every frame gets its own texture, made the first time
	 * it's needed and never uploaded again; only a couple are made per frame across all players, so a crowd of animated
	 * capes and wings coming into view can't stall a frame. Until a frame is ready the nearest ready one is shown.
	 */
	private static Object texture(Asset a, String kind) {
		Platform p = Platform.get();
		if (p == null || a.pixels == null) return null;
		long now = System.currentTimeMillis();
		a.usedAt = now;
		int n = Math.max(1, Math.min(a.frames, a.pixels.length));
		if (a.textures == null || a.textures.length != n) {
			a.textures = new Object[n];
			a.glowTextures = a.glowPixels != null ? new Object[n] : null;
			LIVE.add(a);
		}
		int want = n > 1 ? (int) ((now / a.frameTime) % n) : 0;
		if (a.textures[want] == null && spend()) {
			Object t = p.createTexture("cosmetic_" + kind, a.w, a.h);
			p.uploadTexture(t, a.pixels[want]);
			if (a.glowTextures != null && want < a.glowPixels.length) {
				Object g = p.createTexture("cosmetic_glow", a.w, a.h);
				p.uploadTexture(g, a.glowPixels[want]);
				a.glowTextures[want] = g;
			}
			a.textures[want] = t;
		}
		for (int i = 0; i < n; i++) {
			int f = (want - i + n) % n; // the wanted frame, else the ones before it
			if (a.textures[f] != null) {
				a.shown = f;
				return a.textures[f];
			}
		}
		return null;
	}

	/** The glow texture going with the frame {@link #texture} gave last, or null. */
	private static Object glowTexture(Asset a) {
		Object[] g = a.glowTextures;
		return g == null || a.shown >= g.length ? null : g[a.shown];
	}

	/** Whether another texture may be made this frame (about one frame = 8 ms). */
	private static boolean spend() {
		long t = System.nanoTime();
		if (t - budgetAt > 8_000_000L) {
			budgetAt = t;
			budget = UPLOADS_PER_FRAME;
		}
		if (budget <= 0) return false;
		budget--;
		return true;
	}

	/** Frees the textures of cosmetics nobody has drawn for a minute (the game thread). */
	private static void sweep(Platform p, long now) {
		if (now < nextSweep) return;
		nextSweep = now + 10000;
		for (Iterator<Asset> it = LIVE.iterator(); it.hasNext(); ) {
			Asset a = it.next();
			if (now - a.usedAt < UNUSED_AFTER) continue;
			Object[] t = a.textures, g = a.glowTextures;
			a.textures = null;
			a.glowTextures = null;
			a.shown = 0;
			it.remove();
			if (t != null) for (Object o : t) if (o != null) p.destroyTexture(o);
			if (g != null) for (Object o : g) if (o != null) p.destroyTexture(o);
		}
	}

	private static boolean loggedFailure;

	/** Drawing a cosmetic went wrong: never break the game's rendering for it; say so once in the log. */
	private static void failed(RuntimeException e) {
		if (loggedFailure) return;
		loggedFailure = true;
		Log.error("Polar cosmetics: couldn't draw a cosmetic (skipping it)", e);
	}

	/** Forgets everyone (another account, or the launcher signed out). */
	public static void reset() {
		LOOKS.clear();
		ASKED.clear();
	}

	static int parseColor(String hex) {
		String h = hex == null ? "" : hex.trim().toLowerCase(Locale.ROOT);
		if (h.startsWith("#")) h = h.substring(1);
		if (!h.matches("[0-9a-f]{6}")) return 0;
		return 0xFF000000 | Integer.parseInt(h, 16);
	}

	private static String str(JsonObject o, String key) {
		JsonElement e = o.get(key);
		return e == null || e.isJsonNull() ? "" : e.getAsString();
	}
}
