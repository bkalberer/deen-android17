/* deen: G7 (Android 10) libmot_gpu_mapper wants android::Surface::Surface(sp<IGBP> const&, bool);
 * deen's 12L libgui_vendor only has the (sp<IGBP> const&, bool, sp<IBinder> const&) form.
 * ARM EABI constructors return `this`; sp<> is a single pointer, so a null one is a zero word. */
extern void *_ZN7android7SurfaceC1ERKNS_2spINS_22IGraphicBufferProducerEEEbRKNS1_INS_7IBinderEEE(
	void *thiz, const void *igbp, _Bool controlled, const void *handle);
static const void *const null_sp = 0;
void *_ZN7android7SurfaceC1ERKNS_2spINS_22IGraphicBufferProducerEEEb(void *thiz, const void *igbp, _Bool controlled)
{
	return _ZN7android7SurfaceC1ERKNS_2spINS_22IGraphicBufferProducerEEEbRKNS1_INS_7IBinderEEE(
		thiz, igbp, controlled, &null_sp);
}
