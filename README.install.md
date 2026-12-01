Ghost listens on http://127.0.0.1:2368 and keeps its data in /var/lib/ghost.
The service is installed stopped. After you have looked at the config:

	systemctl enable --now ghost

The setup page is http://127.0.0.1:2368/ghost/
Logs: journalctl -u ghost

Configuration is /etc/ghost/config.production.json (mode 0640, group ghost).
The process reads that file through the symlink
/usr/lib/ghost/config.production.json. Edit the file in /etc as root.
Ghost's working directory has to stay /usr/lib/ghost; the server finds
its own install root from the process working directory.

The url value has to be the address visitors actually use. A reverse
proxy on another host name will not line up until url is changed to
that public address and the service is restarted.

The packaged database is SQLite. That configuration was booted on the
distribution Node with the system libsqlite3. The database file is
/var/lib/ghost/content/data/ghost.db.

MariaDB is the distribution database server. Ghost upstream documents
MySQL 8, and this package was not tested against MariaDB. The mysql2
driver is included. Ghost forces charset utf8mb4 and does not use the
MySQL 8 collation utf8mb4_0900_ai_ci. A site that wants to try MariaDB
replaces the database object with:

	"database": {
	  "client": "mysql2",
	  "connection": {
	    "host": "127.0.0.1",
	    "port": 3306,
	    "user": "ghost",
	    "password": "replace-me",
	    "database": "ghost"
	  }
	}

Create the database and user first, then restart ghost. If migrations
fail, stay on SQLite.

Staff device verification is off, because the default mail transport
has nowhere useful to deliver a sign-in code. Set
security.staffDeviceVerification to true once mail works. Mail uses
Nodemailer's Direct transport from "Ghost <ghost@localhost>". For a
real site, set mail.transport and mail.from to a working account.

Images go through sharp and the system libvips. HEIC and HEIF uploads
are converted with libvips and libheif, not with a bundled WASM codec.
AVIF encode and decode use that same libheif module. Whether HEIC
encode works depends on the system x265 build.

Themes casper and source are installed under /usr/lib/ghost/content/themes
and linked into /var/lib/ghost/content/themes. Replacing a link with a
directory of your own keeps your copy. Removing the path makes tmpfiles
restore the packaged theme on the next boot.

The ghost-nginx subpackage installs a disabled site at
/etc/nginx/sites-available/ghost.conf. It is not linked into
sites-enabled. Point server_name at the public host, set url in the
Ghost config to that same http or https address, link the site, and
reload nginx. The proxy target is 127.0.0.1:2368.

This package does not use ghost-cli. The server is node index.js under
systemd. Upstream's engine field allows Node 22 and 24; the package
runs on the current distribution Node and is rebuilt with it.
