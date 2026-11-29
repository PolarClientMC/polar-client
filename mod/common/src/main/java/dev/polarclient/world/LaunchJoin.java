package dev.polarclient.world;

import dev.polarclient.Log;
import dev.polarclient.platform.Platform;
import net.fabricmc.loader.api.FabricLoader;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

/**
 * "Join this server when the game starts", left by a launcher's Join button (Polar PE's partner servers):
 * polarclient-join.txt in the game folder, the server address on its first line. Read once, a moment after the title
 * screen is up, then deleted; ignored when it's more than five minutes old, so a launch that never happened doesn't
 * join later.
 */
public final class LaunchJoin {
	private static final String FILE = "polarclient-join.txt";
	private static final long MAX_AGE = 5 * 60 * 1000L;
	/** Ticks to wait after the first screen shows, so loading has finished. */
	private static final int SETTLE = 40;

	private static boolean done;
	private static int ticks;

	private LaunchJoin() {
	}

	public static void tick(Platform p) {
		if (done) return;
		if (p.inWorld()) {
			done = true; // already playing: never pull someone out of a world
			return;
		}
		if (p.currentScreen() == null || ++ticks < SETTLE) return;
		done = true;
		Path f = FabricLoader.getInstance().getGameDir().resolve(FILE);
		if (!Files.isRegularFile(f)) return;
		try {
			long age = System.currentTimeMillis() - Files.getLastModifiedTime(f).toMillis();
			String text = new String(Files.readAllBytes(f), StandardCharsets.UTF_8).trim();
			Files.deleteIfExists(f);
			String address = text.isEmpty() ? "" : text.split("\\r?\\n")[0].trim();
			if (age > MAX_AGE || age < -60000L) return;
			if (address.isEmpty() || address.length() > 255 || !address.matches("[A-Za-z0-9._\\-]+(:[0-9]{1,5})?")) return;
			Log.info("Joining " + address + " (asked by the launcher)");
			p.joinServer(address);
		} catch (Exception e) {
			Log.error("Couldn't read " + FILE, e);
		}
	}
}
