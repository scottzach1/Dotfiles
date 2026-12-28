// A module for Waybar that tells popups.py which module the mouse is on. Waybar itself has
// no command for that, and its tooltips can only show text. Build it with hover/build.sh.
//
// It writes "enter NAME X MONITOR_X MONITOR_Y" and "leave" to the input of the command. The
// popups are in another process, so that a problem there cannot take the bar down.
#include <gio/gio.h>
#include <gtk/gtk.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

// From waybar_cffi_module.h
typedef struct wbcffi_module wbcffi_module;
typedef struct {
	wbcffi_module *obj;
	const char *waybar_version;
	GtkContainer *(*get_root_widget)(wbcffi_module *);
	void (*queue_update)(wbcffi_module *);
} wbcffi_init_info;
typedef struct {
	const char *key, *value;
} wbcffi_config_entry;

const size_t wbcffi_version = 1;

typedef struct {
	char *command;
	char **names;
	int socket;
	GtkWidget *root;
	GPtrArray *boxes; // The modules that it listens to
} Hover;

static void start(Hover *self) {
	int pair[2];
	if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, pair) != 0)
		return;
	GSubprocessLauncher *launcher = g_subprocess_launcher_new(G_SUBPROCESS_FLAGS_NONE);
	g_subprocess_launcher_take_stdin_fd(launcher, pair[1]);
	GError *error = NULL;
	GSubprocess *process =
	    g_subprocess_launcher_spawn(launcher, &error, "sh", "-c", self->command, NULL);
	if (process == NULL) {
		g_warning("hover: %s", error->message);
		g_error_free(error);
		close(pair[0]);
	} else {
		self->socket = pair[0]; // The command ends when this closes
		g_object_unref(process);
	}
	g_object_unref(launcher);
}

static void tell(Hover *self, const char *line) {
	// Never waits, and gets no SIGPIPE, because both would stop the bar.
	const int flags = MSG_DONTWAIT | MSG_NOSIGNAL;
	if (self->socket >= 0 && send(self->socket, line, strlen(line), flags) >= 0)
		return;
	if (self->socket >= 0)
		close(self->socket);
	self->socket = -1;
	start(self);
	if (self->socket >= 0)
		send(self->socket, line, strlen(line), flags);
}

static gboolean on_enter(GtkWidget *box, GdkEventCrossing *event, gpointer data) {
	if (event->detail == GDK_NOTIFY_INFERIOR) // From a button inside it
		return FALSE;
	GtkWidget *module = g_object_get_data(G_OBJECT(box), "hover-module");
	GtkWidget *bar = gtk_widget_get_toplevel(box);
	int x = 0, y = 0;
	if (!gtk_widget_translate_coordinates(module, bar, 0, 0, &x, &y))
		return FALSE;
	x += gtk_widget_get_allocated_width(module) / 2;
	GdkRectangle monitor = {0};
	gdk_monitor_get_geometry(
	    gdk_display_get_monitor_at_window(gtk_widget_get_display(bar), gtk_widget_get_window(bar)),
	    &monitor);
	char *line = g_strdup_printf("enter %s %d %d %d\n", gtk_widget_get_name(module), x, monitor.x,
	                             monitor.y);
	tell(data, line);
	g_free(line);
	return FALSE;
}

static gboolean on_leave(GtkWidget *box, GdkEventCrossing *event, gpointer data) {
	(void)box;
	if (event->detail != GDK_NOTIFY_INFERIOR)
		tell(data, "leave\n");
	return FALSE;
}

static void attach(GtkWidget *widget, gpointer data) {
	Hover *self = data;
	GtkWidget *box = gtk_widget_get_ancestor(widget, GTK_TYPE_EVENT_BOX);
	if (box != NULL &&
	    g_strv_contains((const char *const *)self->names, gtk_widget_get_name(widget))) {
		g_object_set_data(G_OBJECT(box), "hover-module", widget);
		gtk_widget_add_events(box, GDK_ENTER_NOTIFY_MASK | GDK_LEAVE_NOTIFY_MASK);
		g_signal_connect(box, "enter-notify-event", G_CALLBACK(on_enter), self);
		g_signal_connect(box, "leave-notify-event", G_CALLBACK(on_leave), self);
		g_ptr_array_add(self->boxes, g_object_ref(box));
	}
	if (GTK_IS_CONTAINER(widget))
		gtk_container_forall(GTK_CONTAINER(widget), attach, self);
}

// By then the bar has all of its modules.
static void on_map(GtkWidget *root, gpointer data) {
	Hover *self = data;
	if (self->boxes->len == 0)
		attach(gtk_bin_get_child(GTK_BIN(gtk_widget_get_toplevel(root))), self);
}

void *wbcffi_init(const wbcffi_init_info *info, const wbcffi_config_entry *config, size_t length) {
	Hover *self = g_new0(Hover, 1);
	self->socket = -1;
	self->boxes = g_ptr_array_new_with_free_func(g_object_unref);
	for (size_t i = 0; i < length; i++) {
		if (strcmp(config[i].key, "command") == 0)
			self->command = g_strdup(config[i].value);
		else if (strcmp(config[i].key, "names") == 0)
			self->names = g_strsplit(config[i].value, " ", -1);
	}
	if (self->command == NULL || self->names == NULL) {
		g_warning("hover: needs a command and names");
		g_free(self->command);
		g_strfreev(self->names);
		g_ptr_array_unref(self->boxes);
		g_free(self);
		return NULL;
	}
	self->root = g_object_ref(GTK_WIDGET(info->get_root_widget(info->obj)));
	g_signal_connect(self->root, "map", G_CALLBACK(on_map), self);
	start(self);
	return self;
}

void wbcffi_deinit(void *instance) {
	Hover *self = instance;
	for (guint i = 0; i < self->boxes->len; i++)
		g_signal_handlers_disconnect_by_data(self->boxes->pdata[i], self);
	g_signal_handlers_disconnect_by_data(self->root, self);
	g_ptr_array_unref(self->boxes);
	g_object_unref(self->root);
	if (self->socket >= 0)
		close(self->socket);
	g_free(self->command);
	g_strfreev(self->names);
	g_free(self);
}
