package dev.polarclient.cosmetics;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Polar name tags: the badges shown after a player's name (above their head and in the tab list), given by admins.
 * Each is drawn from the polarclient:tags font, made by tools/cosmetics/tags.py together with the list of tags
 * ({@link PolarTagList}): a row of animation frames per tag, so the shine can sweep across it.
 */
public final class PolarTags {
	public static final class Def {
		public final String id, label, anim;
		/** The first glyph of the tag's frames in the polarclient:tags font. */
		public final int glyph;
		public final int frames;
		/** Its main colour (for places that can't draw the badge, and older text-only spots). */
		public final int color;
		/** A plain fallback symbol. */
		public final String icon = "◆";

		public Def(String id, String label, int glyph, int frames, String anim, int color) {
			this.id = id;
			this.label = label;
			this.glyph = glyph;
			this.frames = frames;
			this.anim = anim;
			this.color = color;
		}

		/**
		 * The glyph to draw now. "shine": a shine sweeps across every 3.2 s, then it rests on its last frame; "blink"
		 * and "rainbow" loop all the time. seed spreads players out so their tags don't all flash together.
		 */
		public String frame(long now, int seed) {
			int f;
			long t = now + (seed & 0xFFFF) * 37L;
			if ("shine".equals(anim)) {
				long c = Math.floorMod(t, 3200L);
				f = c < (frames / 2) * 70L ? (int) (c / 70) : frames - 1;
			} else {
				f = (int) Math.floorMod(t / 90, (long) frames);
			}
			return String.valueOf((char) (glyph + f));
		}

		/**
		 * The tag as bold coloured text with section-sign codes, for versions that can't draw the badge (1.8.9):
		 * its label in the nearest chat colour; "rainbow" tags cycle their letters through the colours.
		 */
		public String legacyText(long now, int seed) {
			StringBuilder out = new StringBuilder();
			if ("rainbow".equals(anim)) {
				long t = (now + (seed & 0xFFFF) * 37L) / 120;
				for (int i = 0; i < label.length(); i++)
					out.append('\u00a7').append(RAINBOW[(int) Math.floorMod(t + i, (long) RAINBOW.length)]).append("\u00a7l").append(label.charAt(i));
			} else {
				out.append('\u00a7').append(nearestCode(color)).append("\u00a7l").append(label);
			}
			return out.append("\u00a7r").toString();
		}
	}

	private static final char[] RAINBOW = {'c', '6', 'e', 'a', 'b', '9', 'd'};
	/** The bright chat colours and the hue each one reads as (light purple reads as violet-pink). */
	private static final char[] HUE_CODES = {'c', '6', 'e', 'a', 'b', '9', 'd'};
	private static final float[] HUES = {0, 40, 60, 120, 180, 240, 285};

	/**
	 * The chat colour code that reads closest to an RGB colour, matched by hue: tag colours are bright pastels, which a
	 * plain RGB distance turns grey. Colourless ones are white.
	 */
	static char nearestCode(int rgb) {
		float r = ((rgb >> 16) & 255) / 255f, g = ((rgb >> 8) & 255) / 255f, b = (rgb & 255) / 255f;
		float max = Math.max(r, Math.max(g, b)), min = Math.min(r, Math.min(g, b));
		if (max - min < 0.12f) return 'f';
		float h;
		if (max == r) h = 60 * (((g - b) / (max - min) + 6) % 6);
		else if (max == g) h = 60 * ((b - r) / (max - min) + 2);
		else h = 60 * ((r - g) / (max - min) + 4);
		int best = 0;
		float bestD = 999;
		for (int i = 0; i < HUES.length; i++) {
			float d = Math.abs(h - HUES[i]);
			d = Math.min(d, 360 - d);
			if (d < bestD) { bestD = d; best = i; }
		}
		return HUE_CODES[best];
	}

	private static final Map<String, Def> DEFS = new LinkedHashMap<>();

	static {
		PolarTagList.register();
	}

	static void add(Def d) {
		DEFS.put(d.id, d);
	}

	public static Def get(String id) {
		return DEFS.get(id);
	}

	public static Map<String, Def> all() {
		return Collections.unmodifiableMap(DEFS);
	}

	private PolarTags() {
	}
}
