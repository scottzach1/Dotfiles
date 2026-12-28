// The SDL client of FreeRDP sends no frame when only the focus changes. River waits up to 100 ms
// for one at each change, and holds up the whole screen. This sends an empty one.
#define _GNU_SOURCE
#include <SDL3/SDL.h>
#include <dlfcn.h>
#include <wayland-client.h>

static Uint64 until;

static void commit_windows(void)
{
	SDL_Window **windows = SDL_GetWindows(NULL);
	for (int i = 0; windows && windows[i]; i++) {
		SDL_PropertiesID props = SDL_GetWindowProperties(windows[i]);
		struct wl_surface *surface = SDL_GetPointerProperty(props, SDL_PROP_WINDOW_WAYLAND_SURFACE_POINTER, NULL);
		struct wl_display *display = SDL_GetPointerProperty(props, SDL_PROP_WINDOW_WAYLAND_DISPLAY_POINTER, NULL);
		// Before its first frame a window must not send an empty one.
		if (!surface || !display || !SDL_GetPointerProperty(props, SDL_PROP_WINDOW_WAYLAND_XDG_TOPLEVEL_POINTER, NULL))
			continue;
		wl_surface_commit(surface);
		wl_display_flush(display);
	}
	SDL_free(windows);
}

bool SDL_WaitEventTimeout(SDL_Event *event, Sint32 timeout)
{
	static bool (*real)(SDL_Event *, Sint32);
	if (!real)
		real = (bool (*)(SDL_Event *, Sint32))dlsym(RTLD_NEXT, "SDL_WaitEventTimeout");
	// The focus may change a moment before river asks for the frame.
	while (SDL_GetTicks() < until) {
		commit_windows();
		if (real(event, 5))
			return true;
	}
	return real(event, timeout);
}

int SDL_PeepEvents(SDL_Event *events, int count, SDL_EventAction action, Uint32 first, Uint32 last)
{
	static int (*real)(SDL_Event *, int, SDL_EventAction, Uint32, Uint32);
	if (!real)
		real = (int (*)(SDL_Event *, int, SDL_EventAction, Uint32, Uint32))dlsym(RTLD_NEXT, "SDL_PeepEvents");
	int got = real(events, count, action, first, last);
	for (int i = 0; action == SDL_GETEVENT && events && i < got; i++)
		if (events[i].type == SDL_EVENT_WINDOW_FOCUS_GAINED || events[i].type == SDL_EVENT_WINDOW_FOCUS_LOST)
			until = SDL_GetTicks() + 40;
	return got;
}
