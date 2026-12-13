package dev.polarclient.cosmetics;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/**
 * A cosmetic model (wings, hats, back items): bones of boxes like Minecraft's own models, plus animations. The same
 * format and maths as the launcher's wardrobe viewer (launcher/src/renderer/cosmetics3d.js), made by
 * tools/cosmetics. Positions are pixels; one block is 16 pixels; y points down and the face is at -z.
 */
final class CosmeticModel {
	private static final float RAD = (float) (Math.PI / 180);
	private static final String[] FACES = {"top", "bottom", "right", "front", "left", "back"};
	// the face normals, in the order of FACES (Minecraft's model space: y down)
	private static final float[][] NORMALS = {{0, -1, 0}, {0, 1, 0}, {-1, 0, 0}, {0, 0, -1}, {1, 0, 0}, {0, 0, 1}};

	static final class Cube {
		float[] from = new float[3], to = new float[3];
		float[][] faces = new float[6][]; // per FACES entry: {u0, v0, u1, v1} texels, or null
		float inflate;
		boolean tint;
	}

	static final class Bone {
		String name;
		float[] pivot = new float[3], rot = new float[3];
		List<Cube> cubes = new ArrayList<>();
		List<Bone> children = new ArrayList<>();
	}

	static final class Anim {
		String bone, type;
		float[] rot = new float[3], pos = new float[3];
		float speed = 1, speedMove = Float.NaN, phase, idle = 1, move = 1, down = 0.38f;
		boolean flap;
		String key;
	}

	/**
	 * How a wing should move beyond its own animation: beat harder or slower, fold in, spread to glide, trail behind
	 * a turn, and be drawn bigger or smaller. Worked out per player in {@link Cosmetics}; {@link #NONE} for anything
	 * that isn't wings.
	 */
	static final class Motion {
		static final Motion NONE = new Motion();
		/** Multiplies how far and how fast the beats go. */
		float amp = 1, speed = 1;
		/** 0..1: folded against the back (sneaking, swimming, riding, sleeping). */
		float fold;
		/** 0..1: spread wide and still (jumping or falling). */
		float glide;
		/** Degrees the wings trail behind a turn of the body. */
		float lag;
		/** Drawn size (1 = as made). */
		float scale = 1;
	}

	/** Pivot (pixels, body space) the wings grow and shrink around: between the shoulder blades. */
	private static final float SCALE_X = 0, SCALE_Y = 2.5f, SCALE_Z = 2.3f;
	/** Where this model grows and shrinks around (the wing size setting): its own "scaleAbout", or the default. */
	final float[] scaleAbout = {SCALE_X, SCALE_Y, SCALE_Z};
	/** The sizes the wing size setting may draw it at (a model fitted to clear the player can pin it: [1, 1]). */
	final float[] sizeRange = {0, 100};

	final boolean head;
	final int texW, texH, frames, frameTime;
	final boolean glow, translucent;
	final List<Bone> bones = new ArrayList<>();
	final List<Anim> anims = new ArrayList<>();
	/** Keyframe clips by state ("idle", "walk", ...) and springs (see {@link Keyframes}); empty for older models. */
	final Map<String, Keyframes.Clip> clips;
	final List<Keyframes.Spring> springs;
	/** Companions only: how it moves (see {@link Companion.Config}), else null. */
	final Companion.Config companion;

	CosmeticModel(JsonObject o) {
		head = "head".equals(str(o, "anchor"));
		JsonArray size = o.getAsJsonArray("size");
		texW = size.get(0).getAsInt();
		texH = size.get(1).getAsInt();
		frames = Math.max(1, num(o, "frames", 1));
		frameTime = Math.max(16, num(o, "frameTime", 100));
		glow = o.has("glow") && !o.get("glow").isJsonNull();
		translucent = o.has("translucent") && o.get("translucent").getAsBoolean();
		if (o.has("scaleAbout") && o.get("scaleAbout").isJsonArray()) vec(o, "scaleAbout", scaleAbout);
		if (o.has("sizeRange") && o.get("sizeRange").isJsonArray() && o.getAsJsonArray("sizeRange").size() == 2) {
			sizeRange[0] = o.getAsJsonArray("sizeRange").get(0).getAsFloat();
			sizeRange[1] = o.getAsJsonArray("sizeRange").get(1).getAsFloat();
		}
		for (JsonElement b : o.getAsJsonArray("bones")) bones.add(bone(b.getAsJsonObject()));
		if (o.has("anims")) {
			for (JsonElement e : o.getAsJsonArray("anims")) {
				JsonObject a = e.getAsJsonObject();
				Anim an = new Anim();
				an.bone = str(a, "bone");
				an.type = str(a, "type");
				vec(a, "rot", an.rot);
				vec(a, "pos", an.pos);
				an.speed = fnum(a, "speed", 1);
				an.speedMove = fnum(a, "speedMove", Float.NaN);
				an.phase = fnum(a, "phase", 0);
				an.idle = fnum(a, "idle", 1);
				an.move = fnum(a, "move", 1);
				an.down = Math.max(0.05f, Math.min(0.95f, fnum(a, "down", 0.38f)));
				an.flap = "flap".equals(an.type);
				an.key = an.bone + ':' + an.type + ':' + an.phase + ':' + anims.size();
				anims.add(an);
			}
		}
		clips = Keyframes.clips(o.get("animations"));
		springs = Keyframes.springs(o.get("physics"));
		companion = "companion".equals(str(o, "anchor")) ? new Companion.Config(o.get("companion")) : null;
	}

	/** Whether this model moves by keyframes or springs (needs a per-player {@link Keyframes.Rig}). */
	boolean rigged() {
		return !clips.isEmpty() || !springs.isEmpty();
	}

	private static Bone bone(JsonObject o) {
		Bone b = new Bone();
		b.name = str(o, "name");
		vec(o, "pivot", b.pivot);
		vec(o, "rot", b.rot);
		if (o.has("cubes")) {
			for (JsonElement e : o.getAsJsonArray("cubes")) {
				JsonObject c = e.getAsJsonObject();
				Cube cube = new Cube();
				vec(c, "from", cube.from);
				vec(c, "to", cube.to);
				cube.inflate = fnum(c, "inflate", 0);
				cube.tint = c.has("tint") && c.get("tint").getAsBoolean();
				JsonObject faces = c.getAsJsonObject("faces");
				for (int i = 0; i < FACES.length; i++) {
					if (faces != null && faces.has(FACES[i])) {
						JsonArray r = faces.getAsJsonArray(FACES[i]);
						cube.faces[i] = new float[] {r.get(0).getAsFloat(), r.get(1).getAsFloat(), r.get(2).getAsFloat(), r.get(3).getAsFloat()};
					}
				}
				b.cubes.add(cube);
			}
		}
		if (o.has("children")) for (JsonElement e : o.getAsJsonArray("children")) b.children.add(bone(e.getAsJsonObject()));
		return b;
	}

	/**
	 * Poses the model and adds its quads. phases: this player's animation clocks (advanced by dt seconds); moving: 0
	 * standing still .. 1 walking; timeMs: a shared clock for spinning parts; tint: ARGB for the player's colour.
	 */
	void emit(Map<String, Float> phases, float dt, float moving, long timeMs, int tint, RenderBatch base, RenderBatch glowBatch) {
		emit(phases, dt, moving, timeMs, tint, base, glowBatch, Motion.NONE);
	}

	void emit(Map<String, Float> phases, float dt, float moving, long timeMs, int tint, RenderBatch base, RenderBatch glowBatch, Motion motion) {
		emit(phases, dt, moving, timeMs, tint, base, glowBatch, motion, null);
	}

	/**
	 * keyed: this frame's keyframe and spring pose by bone ({rx, ry, rz, px, py, pz, sx, sy, sz}, see
	 * {@link Keyframes#play}), or null.
	 */
	void emit(Map<String, Float> phases, float dt, float moving, long timeMs, int tint, RenderBatch base, RenderBatch glowBatch, Motion motion,
			Map<String, float[]> keyed) {
		emit(null, phases, dt, moving, timeMs, tint, base, glowBatch, motion, keyed);
	}

	/** The same, posed from the matrix `at` instead of the body (companions, drawn where they are in the world). */
	void emit(float[] at, Map<String, Float> phases, float dt, float moving, long timeMs, int tint, RenderBatch base, RenderBatch glowBatch, Motion motion,
			Map<String, float[]> keyed) {
		java.util.HashMap<String, float[]> pose = new java.util.HashMap<>();
		if (keyed != null) {
			for (Map.Entry<String, float[]> e : keyed.entrySet()) pose.put(e.getKey(), e.getValue().clone());
		}
		for (Anim a : anims) {
			float[] v = pose.get(a.bone);
			if (v == null) pose.put(a.bone, v = Keyframes.base());
			if ("spin".equals(a.type)) {
				float t = (timeMs % 3600000L) / 1000f;
				for (int i = 0; i < 3; i++) v[i] += a.rot[i] * t;
				continue;
			}
			float speedMove = Float.isNaN(a.speedMove) ? a.speed : a.speedMove;
			float speed = (a.speed + (speedMove - a.speed) * moving) * motion.speed;
			Float ph = phases.get(a.key);
			float phase = ((ph == null ? 0 : ph) + dt * speed) % 1000f;
			phases.put(a.key, phase);
			float amp = (a.idle + (a.move - a.idle) * moving) * motion.amp;
			float s = (a.flap ? beat(phase + a.phase / (float) (2 * Math.PI), a.down) : (float) Math.sin(2 * Math.PI * phase + a.phase)) * amp;
			for (int i = 0; i < 3; i++) {
				v[i] += a.rot[i] * s;
				v[3 + i] += a.pos[i] * s;
			}
		}
		float size = Math.max(sizeRange[0], Math.min(sizeRange[1], motion.scale));
		float[] root = at != null ? at : size == 1 ? Mat4.identity() : Mat4.scaleAbout(size, scaleAbout[0] / 16f, scaleAbout[1] / 16f, scaleAbout[2] / 16f);
		boolean shaped = motion.fold != 0 || motion.glide != 0 || motion.lag != 0;
		for (Bone b : bones) {
			if (shaped) {
				// fold back and droop, or open up and lift, mirrored for the right wing; trail the turn on both
				float side = b.pivot[0] >= 0 ? 1 : -1;
				float[] v = pose.get(b.name);
				if (v == null) pose.put(b.name, v = Keyframes.base());
				v[1] += side * (-38 * motion.fold + 14 * motion.glide) + motion.lag;
				v[2] += side * (10 * motion.fold - 7 * motion.glide);
			}
			walk(b, root, pose, tint, base, glowBatch);
		}
	}

	/**
	 * A real wing beat over one cycle (p in cycles): a quick power stroke from +1 to -1 taking the share `down` of
	 * the cycle, then a slower recovery back to +1. Smooth at both turns.
	 */
	static float beat(float p, float down) {
		p = p - (float) Math.floor(p);
		return p < down ? (float) Math.cos(Math.PI * p / down) : (float) -Math.cos(Math.PI * (p - down) / (1 - down));
	}

	private void walk(Bone b, float[] parent, Map<String, float[]> pose, int tint, RenderBatch base, RenderBatch glowBatch) {
		float[] an = pose.get(b.name);
		float px = b.pivot[0], py = b.pivot[1], pz = b.pivot[2];
		float rx = b.rot[0], ry = b.rot[1], rz = b.rot[2];
		if (an != null) {
			rx += an[0];
			ry += an[1];
			rz += an[2];
			px += an[3];
			py += an[4];
			pz += an[5];
		}
		float[] m = Mat4.part(parent, px, py, pz, rx * RAD, ry * RAD, rz * RAD);
		if (an != null && (an[6] != 1 || an[7] != 1 || an[8] != 1)) m = Mat4.mul(m, Mat4.scale(an[6], an[7], an[8]));
		float[] p = new float[12], n = new float[3];
		for (Cube c : b.cubes) {
			float g = c.inflate;
			float x0 = (c.from[0] - g) / 16f, y0 = (c.from[1] - g) / 16f, z0 = (c.from[2] - g) / 16f;
			float x1 = (c.to[0] + g) / 16f, y1 = (c.to[1] + g) / 16f, z1 = (c.to[2] + g) / 16f;
			// corners as Minecraft numbers them: v0 (x0,y0,z0) v1 (x1,y0,z0) v2 (x1,y1,z0) v3 (x0,y1,z0) v4..v7 the same at z1
			float[][] v = {{x0, y0, z0}, {x1, y0, z0}, {x1, y1, z0}, {x0, y1, z0}, {x0, y0, z1}, {x1, y0, z1}, {x1, y1, z1}, {x0, y1, z1}};
			int[][] order = {{5, 4, 0, 1}, {2, 3, 7, 6}, {0, 4, 7, 3}, {1, 0, 3, 2}, {5, 1, 2, 6}, {4, 5, 6, 7}};
			int color = c.tint ? tint : 0xFFFFFFFF;
			for (int f = 0; f < 6; f++) {
				float[] r = c.faces[f];
				if (r == null) continue;
				float u0 = r[0] / texW, v0 = r[1] / texH, u1 = r[2] / texW, v1 = r[3] / texH;
				if (f == 1) { // Minecraft flips the bottom face's texture
					float t = v0;
					v0 = v1;
					v1 = t;
				}
				for (int k = 0; k < 4; k++) {
					float[] c3 = v[order[f][k]];
					Mat4.point(m, c3[0], c3[1], c3[2], p, k * 3);
				}
				Mat4.dir(m, NORMALS[f][0], NORMALS[f][1], NORMALS[f][2], n, 0);
				float[] us = {u1, u0, u0, u1}, vs = {v0, v0, v1, v1};
				for (int k = 0; k < 4; k++) base.vertex(p[k * 3], p[k * 3 + 1], p[k * 3 + 2], us[k], vs[k], n[0], n[1], n[2], color);
				if (glowBatch != null) {
					for (int k = 0; k < 4; k++) glowBatch.vertex(p[k * 3], p[k * 3 + 1], p[k * 3 + 2], us[k], vs[k], n[0], n[1], n[2], 0xFFFFFFFF);
				}
			}
		}
		for (Bone ch : b.children) walk(ch, m, pose, tint, base, glowBatch);
	}

	private static String str(JsonObject o, String k) {
		JsonElement e = o.get(k);
		return e == null || e.isJsonNull() ? "" : e.getAsString();
	}

	private static int num(JsonObject o, String k, int def) {
		JsonElement e = o.get(k);
		return e == null || e.isJsonNull() ? def : e.getAsInt();
	}

	private static float fnum(JsonObject o, String k, float def) {
		JsonElement e = o.get(k);
		return e == null || e.isJsonNull() ? def : e.getAsFloat();
	}

	private static void vec(JsonObject o, String k, float[] out) {
		JsonElement e = o.get(k);
		if (e == null || !e.isJsonArray()) return;
		JsonArray a = e.getAsJsonArray();
		for (int i = 0; i < 3 && i < a.size(); i++) out[i] = a.get(i).getAsFloat();
	}
}
