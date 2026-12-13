package dev.polarclient.cosmetics;

import com.google.gson.JsonElement;
import com.google.gson.JsonObject;

/**
 * Companions: a small pet that follows its owner, looks at them and reacts to what they do. The same rules as the
 * launcher's wardrobe (launcher/src/renderer/companion.js), so the wardrobe shows what players see in game.
 *
 * World space is Minecraft's: blocks, y up; a yaw of 0 faces +z and the facing direction is (-sin yaw, 0, cos yaw).
 * Each viewer simulates everyone's companion from where their owner is, so nothing extra goes over the network.
 */
final class Companion {
	private static final float DEG = (float) (180 / Math.PI);
	private static final float STEP = 1f / 60;

	/** A model's "companion" block, with defaults. */
	static final class Config {
		boolean fly, hop;
		float speed, height, bob, side = 0.95f, back = 0.75f, leash = 12, scale = 1;
		String head = "head";

		Config(JsonElement e) {
			JsonObject c = e != null && e.isJsonObject() ? e.getAsJsonObject() : new JsonObject();
			fly = "fly".equals(str(c, "kind"));
			hop = c.has("hop") && c.get("hop").getAsBoolean();
			speed = num(c, "speed", fly ? 5 : 4.3f);
			if (speed <= 0) speed = fly ? 5 : 4.3f;
			height = num(c, "height", fly ? 1.5f : 0);
			bob = num(c, "bob", fly ? 0.08f : 0);
			side = num(c, "side", 0.95f);
			back = num(c, "back", 0.75f);
			leash = num(c, "leash", 12);
			if (leash <= 0) leash = 12;
			scale = num(c, "scale", 1);
			if (scale <= 0) scale = 1;
			String h = str(c, "head");
			if (!h.isEmpty()) head = h;
		}
	}

	/** Where the owner is and what they are doing this frame. */
	static final class Owner {
		double x, y, z;
		float yaw;
		boolean onGround = true, sneaking;
		float eye = 1.62f;
	}

	/** Blocks companions stand on (walkers) or rise over (flyers). */
	interface World {
		boolean solid(int x, int y, int z);
	}

	/** One companion's state (per player, render thread). */
	static final class State {
		double x, y, z;
		float vx, vy, vz, yaw, headYaw, headPitch, still, sleep, happy, spin, lastSneakAt = -10, ownerSpeed, stuck, lastDist, time, poof = -10, hopAt = -10;
		boolean onGround = true, following, lastSneak, ownerGround = true;
		double ownerX, ownerZ;
	}

	private Companion() {
	}

	static State create(Config cfg, Owner o, World w) {
		State c = new State();
		double[] a = anchor(cfg, o, 0);
		c.x = a[0];
		c.z = a[2];
		c.y = cfg.fly ? a[1] : groundAt(w, a[0], o.y + 1, a[2]);
		c.yaw = o.yaw;
		c.ownerX = o.x;
		c.ownerZ = o.z;
		return c;
	}

	/** Where it likes to be: beside and a little behind the owner (and up in the air for flyers). */
	static double[] anchor(Config cfg, Owner o, float time) {
		double yr = o.yaw / DEG;
		double fx = -Math.sin(yr), fz = Math.cos(yr); // facing
		double rx = -Math.cos(yr), rz = -Math.sin(yr); // the owner's right
		double bob = cfg.bob * Math.sin(time * 2.1);
		return new double[] {o.x + rx * cfg.side - fx * cfg.back, o.y + cfg.height + bob, o.z + rz * cfg.side - fz * cfg.back};
	}

	/** The top of the ground under (x, z), looking down from y. */
	static double groundAt(World w, double x, double y, double z) {
		int bx = (int) Math.floor(x), bz = (int) Math.floor(z), top = (int) Math.floor(y + 0.5);
		for (int by = top; by >= top - 4; by--) if (w.solid(bx, by, bz)) return by + 1;
		return y - 4;
	}

	private static float yawOf(double dx, double dz) {
		return (float) Math.atan2(-dx, dz) * DEG;
	}

	private static float wrap(float a) {
		a %= 360;
		return a > 180 ? a - 360 : a < -180 ? a + 360 : a;
	}

	private static float ease(float dt, float tau) {
		return 1 - (float) Math.exp(-dt / tau);
	}

	private static float clamp(float v, float lo, float hi) {
		return v < lo ? lo : v > hi ? hi : v;
	}

	/** Advances the companion by dt seconds (in small fixed steps, so it moves the same at any frame rate). */
	static void step(State c, Config cfg, Owner o, float dt, World w) {
		for (float left = Math.min(dt, 0.25f); left > 1e-6f; left -= STEP) tick(c, cfg, o, Math.min(STEP, left), w);
	}

	private static void tick(State c, Config cfg, Owner o, float dt, World w) {
		c.time += dt;
		float t = c.time;
		// how the owner moves: standing still a while puts it to sleep, crouching twice quickly makes it happy
		float ov = (float) (Math.hypot(o.x - c.ownerX, o.z - c.ownerZ) / dt);
		c.ownerSpeed += (ov - c.ownerSpeed) * ease(dt, 0.15f);
		c.ownerX = o.x;
		c.ownerZ = o.z;
		boolean jumped = c.ownerGround && !o.onGround;
		c.ownerGround = o.onGround;
		c.still = c.ownerSpeed > 0.2f || !c.ownerGround ? 0 : c.still + dt;
		if (o.sneaking && !c.lastSneak) {
			if (t - c.lastSneakAt < 0.7f) {
				c.happy = 1.6f;
				c.spin = 0;
				c.lastSneakAt = -10;
			} else {
				c.lastSneakAt = t;
			}
		}
		c.lastSneak = o.sneaking;
		if (c.happy > 0) {
			c.happy = Math.max(0, c.happy - dt);
			c.spin = Math.min(1, c.spin + dt / 0.9f);
		}

		double[] a = anchor(cfg, o, t);
		double dx = a[0] - c.x, dz = a[2] - c.z;
		float dist = (float) Math.hypot(dx, dz);
		// too far (a teleport, a respawn) or stuck: a poof, and it's back beside you
		if (Math.hypot(dist, a[1] - c.y) > cfg.leash || c.stuck > 1.6f) {
			c.x = a[0];
			c.z = a[2];
			c.y = cfg.fly ? a[1] : groundAt(w, a[0], o.y + 1, a[2]);
			c.vx = c.vz = c.vy = 0;
			c.stuck = 0;
			c.poof = t;
			c.following = false;
			dx = dz = 0;
			dist = 0;
		}
		boolean sleepy = c.still > 8 && dist < 2.5f && c.happy <= 0;
		c.sleep = sleepy ? Math.min(1, c.sleep + dt / 0.8f) : Math.max(0, c.sleep - dt / 0.3f);

		// follow: start when it's fallen behind, stop once it's close (so it doesn't jitter at your feet)
		if (!c.following && dist > 1.1f) c.following = true;
		if (c.following && dist < 0.3f) c.following = false;
		float top = cfg.speed * (dist > 4 ? 2 : 1.25f);
		float want = c.following ? clamp((dist - 0.2f) * 4, 0, top) : 0;
		float tvx = dist > 1e-4f ? (float) (dx / dist * want) : 0, tvz = dist > 1e-4f ? (float) (dz / dist * want) : 0;
		float k = ease(dt, cfg.fly ? 0.32f : 0.2f);
		c.vx += (tvx - c.vx) * k;
		c.vz += (tvz - c.vz) * k;
		boolean hopping = cfg.hop && !cfg.fly;
		if (!hopping || !c.onGround || want < 0.2f) {
			c.x += c.vx * dt;
			c.z += c.vz * dt;
		}

		if (cfg.fly) {
			// hover at its height (and rise over blocks in the way); land beside you to sleep
			double floor = groundAt(w, c.x, Math.max(c.y, o.y) + 1, c.z);
			double ty = c.sleep > 0.5f ? floor : Math.max(a[1], floor + 0.4);
			if (w.solid((int) Math.floor(c.x), (int) Math.floor(c.y + 0.3), (int) Math.floor(c.z))) ty = Math.max(ty, Math.floor(c.y + 0.3) + 1.4);
			float vy = (float) (ty - c.y) * (c.sleep > 0.5f ? 3 : 4);
			c.vy += (vy - c.vy) * ease(dt, 0.12f);
			c.y += c.vy * dt;
			c.onGround = c.sleep > 0.5f && c.y - floor < 0.05;
		} else {
			// stand on the ground: fall, land, step and hop up blocks
			c.vy -= 30 * dt;
			c.y += c.vy * dt;
			double g = groundAt(w, c.x, c.y + 0.6, c.z);
			if (c.y <= g) {
				boolean landed = !c.onGround;
				c.y = g;
				c.vy = 0;
				c.onGround = true;
				if (landed) c.hopAt = -10;
			} else if (c.y > g + 0.05) {
				c.onGround = false;
			}
			if (c.onGround) {
				float sp = (float) Math.hypot(c.vx, c.vz);
				double ax = sp > 0.3f ? c.x + c.vx / sp * 0.5 : c.x, az = sp > 0.3f ? c.z + c.vz / sp * 0.5 : c.z;
				int by = (int) Math.floor(c.y + 0.1);
				boolean blocked = sp > 0.3f && w.solid((int) Math.floor(ax), by, (int) Math.floor(az));
				boolean high = blocked && w.solid((int) Math.floor(ax), by + 1, (int) Math.floor(az));
				if (blocked) c.vy = high ? 9.4f : 7.6f;              // up a block, or try a big hop over a wall
				else if (jumped && dist < 4) c.vy = 6.2f;            // you jumped: it hops too
				else if (c.happy > 1.5f) c.vy = 5.5f;                // a happy hop
				else if (hopping && want > 0.2f) c.vy = 5.8f;        // a snowman hops along
				if (c.vy > 0) {
					c.onGround = false;
					c.hopAt = t;
				}
			}
		}
		// stuck: it wants to go but gets no closer
		c.stuck = c.following && dist > 1.5f && dist >= c.lastDist - 0.4f * dt ? c.stuck + dt : 0;
		c.lastDist = dist;

		// turn: face where it's going, or you when it stops
		float sp = (float) Math.hypot(c.vx, c.vz);
		float ty = sp > 0.35f ? yawOf(c.vx, c.vz) : yawOf(o.x - c.x, o.z - c.z);
		if (c.sleep < 0.5f) c.yaw = wrap(c.yaw + wrap(ty - c.yaw) * ease(dt, sp > 0.35f ? 0.12f : 0.35f));
		// and look at you: head towards your eyes, as far as a neck goes
		double ex = o.x - c.x, ez = o.z - c.z, ey = o.y + o.eye - (c.y + (cfg.fly ? 0.45 : 0.55));
		float hy = c.sleep > 0.2f ? 0 : clamp(wrap(yawOf(ex, ez) - c.yaw), -70, 70);
		float hp = c.sleep > 0.2f ? 0 : clamp((float) -Math.atan2(ey, Math.hypot(ex, ez)) * DEG, -40, 35);
		c.headYaw += (hy - c.headYaw) * ease(dt, 0.18f);
		c.headPitch += (hp - c.headPitch) * ease(dt, 0.18f);
	}

	/** The flags its animation clips are picked by ({@link Keyframes#state}). */
	static WingPose pose(State c, Config cfg) {
		float sp = (float) Math.hypot(c.vx, c.vz);
		WingPose p = WingPose.walking(clamp(sp / cfg.speed, 0, 1.2f));
		p.sprinting = sp > cfg.speed * 1.3f;
		p.onGround = cfg.fly || c.onGround;
		p.flying = cfg.fly && sp > 0.5f;
		p.sleeping = c.sleep > 0.5f;
		p.happy = c.happy > 0;
		p.bodyYaw = c.yaw;
		return p;
	}

	/** The extra turn of the whole body: a happy spin (degrees). */
	static float spinAngle(State c) {
		if (c.happy <= 0) return 0;
		float s = c.spin, e = s < 0.5f ? 2 * s * s : 1 - (float) Math.pow(-2 * s + 2, 2) / 2;
		return e * 360;
	}

	private static String str(JsonObject o, String k) {
		JsonElement e = o.get(k);
		return e == null || e.isJsonNull() ? "" : e.getAsString();
	}

	private static float num(JsonObject o, String k, float def) {
		JsonElement e = o.get(k);
		return e == null || e.isJsonNull() ? def : e.getAsFloat();
	}
}
