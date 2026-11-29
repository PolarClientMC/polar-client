package dev.polarclient.util;

/**
 * Whether the game is played with touch: started from Polar PE or another PojavLauncher-based Android launcher
 * (they all set pojav.path.minecraft). Polar's screens make small handles bigger for fingers then.
 */
public final class Touch {
	private static Boolean touch;

	private Touch() {
	}

	public static boolean on() {
		if (touch == null) {
			boolean t;
			try {
				t = System.getProperty("pojav.path.minecraft") != null || System.getenv("POJAV_NATIVEDIR") != null;
			} catch (SecurityException e) {
				t = false;
			}
			touch = t;
		}
		return touch;
	}
}
