package dev.polarclient.impl.mixin;

import dev.polarclient.cosmetics.Cosmetics;
import net.minecraft.client.network.AbstractClientPlayerEntity;
import net.minecraft.util.Identifier;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Polar capes in place of the game's cape, and Polar skins in place of the skin. (In these mappings getSkinId is the cape; getCapeId is the skin.) */
@Mixin(AbstractClientPlayerEntity.class)
public abstract class AbstractClientPlayerEntityMixin {
	@Inject(method = "getSkinId", at = @At("RETURN"), cancellable = true)
	private void polar$cape(CallbackInfoReturnable<Identifier> cir) {
		Object tex = Cosmetics.capeTexture(((AbstractClientPlayerEntity) (Object) this).getUuid());
		if (tex instanceof Identifier) cir.setReturnValue((Identifier) tex);
	}

	@Inject(method = "getCapeId", at = @At("RETURN"), cancellable = true, require = 0)
	private void polar$skin(CallbackInfoReturnable<Identifier> cir) {
		Identifier now = cir.getReturnValue();
		Object tex = Cosmetics.skinTexture(((AbstractClientPlayerEntity) (Object) this).getUuid(), now == null ? null : now.toString());
		if (tex instanceof Identifier) cir.setReturnValue((Identifier) tex);
	}

	/** The arm style goes with the Polar skin ("slim" or "default", the game's names for its two player models). */
	@Inject(method = "getModel", at = @At("RETURN"), cancellable = true, require = 0)
	private void polar$model(CallbackInfoReturnable<String> cir) {
		AbstractClientPlayerEntity self = (AbstractClientPlayerEntity) (Object) this;
		Identifier now = self.getCapeId();
		if (now != null && now.toString().startsWith(dev.polarclient.Polar.MOD_ID + ":")) cir.setReturnValue(Cosmetics.skinSlim(self.getUuid()) ? "slim" : "default");
	}
}
