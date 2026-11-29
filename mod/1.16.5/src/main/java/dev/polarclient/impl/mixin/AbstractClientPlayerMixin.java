package dev.polarclient.impl.mixin;

import dev.polarclient.cosmetics.Cosmetics;
import net.minecraft.client.player.AbstractClientPlayer;
import net.minecraft.resources.ResourceLocation;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Polar capes in place of the game's cape (the elytra uses it too), and Polar skins in place of the skin. */
@Mixin(AbstractClientPlayer.class)
public abstract class AbstractClientPlayerMixin {
	@Inject(method = "getCloakTextureLocation", at = @At("RETURN"), cancellable = true)
	private void polar$cape(CallbackInfoReturnable<ResourceLocation> cir) {
		Object tex = Cosmetics.capeTexture(((AbstractClientPlayer) (Object) this).getUUID());
		if (tex instanceof ResourceLocation) cir.setReturnValue((ResourceLocation) tex);
	}

	@Inject(method = "getSkinTextureLocation", at = @At("RETURN"), cancellable = true, require = 0)
	private void polar$skin(CallbackInfoReturnable<ResourceLocation> cir) {
		ResourceLocation now = cir.getReturnValue();
		Object tex = Cosmetics.skinTexture(((AbstractClientPlayer) (Object) this).getUUID(), now == null ? null : now.toString());
		if (tex instanceof ResourceLocation) cir.setReturnValue((ResourceLocation) tex);
	}

	/** The arm style goes with the Polar skin ("slim" or "default", the game's names for its two player models). */
	@Inject(method = "getModelName", at = @At("RETURN"), cancellable = true, require = 0)
	private void polar$model(CallbackInfoReturnable<String> cir) {
		AbstractClientPlayer self = (AbstractClientPlayer) (Object) this;
		ResourceLocation now = self.getSkinTextureLocation();
		if (now != null && now.toString().startsWith(dev.polarclient.Polar.MOD_ID + ":")) cir.setReturnValue(Cosmetics.skinSlim(self.getUUID()) ? "slim" : "default");
	}
}
