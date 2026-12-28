%define appdir %{_prefix}/lib/ghost

# Vendored JavaScript. The typelib fileattr matches every .js file and
# walks the typelib directories for each match. Nothing here is a typelib.
%global __typelib_path ^$
# Byte-compilation is for Python modules, not this tree.
%global _python_bytecompile_extra 0
# find-debuginfo extracts symbols for the two addons but no source list.
# The macro must be undefined. Setting it to 0 still enables the package.
%undefine _debugsource_packages
# clean_files removes every file and symlink named core. pnpm uses that
# name for links such as @otplib/core, and Node cannot boot without them.
# Editor backups are deleted from the install root instead.
%global dont_clean_files 1
# relink_symlinks mis-resolves relative pnpm links and does not fix them.
%global dont_relink 1
# bare-* prebuilds are named by platform. Only this one is loaded here.
%ifarch aarch64
%define ghost_prebuild linux-arm64
%else
%define ghost_prebuild linux-x64
%endif

Name:		ghost
Version:	6.85.2
Release:	1
Summary:	Publishing platform
Group:		System/Servers
License:	MIT AND Apache-2.0 AND ISC AND BSD-2-Clause AND BSD-3-Clause AND BlueOak-1.0.0 AND CC0-1.0 AND MIT-0 AND 0BSD AND Unlicense AND Python-2.0 AND (MPL-2.0 OR Apache-2.0)
URL:		https://ghost.org/
Source0:	https://github.com/TryGhost/Ghost/releases/download/v%{version}/ghost-%{version}.tgz
# Production node_modules for this Ghost release. Builders have no
# network. Installed with pnpm (frozen lockfile, scripts ignored) and
# reduced to packages reachable from dependencies and optionalDependencies.
# Prebuilt sharp binaries, the WASM HEIC codec, and compiled addons are
# not included. %%build compiles sharp against the system libvips and
# better-sqlite3 against the system libsqlite3.
Source1:	ghost-modules-%{version}.tar.xz
Source2:	config.production.json
Source3:	README.install.md
# Accept the distribution Node. 6.85.2 requires ^26.15.1 on the 26
# line. The engines patch allows >=22.24.0, which cooker satisfies.
Patch0:		ghost-node-engines.patch
# Convert HEIC with sharp and the system libvips, not a bundled WASM codec.
Patch1:		ghost-heic-sharp.patch
# Link better-sqlite3 with the system libsqlite3. Applied after Source1
# is unpacked, because the gyp file lives in that tree.
Patch2:		ghost-system-sqlite.patch

BuildRequires:	make
BuildRequires:	nodejs >= 22.24.0
BuildRequires:	pkgconfig(sqlite3)
BuildRequires:	pkgconfig(vips-cpp)
BuildRequires:	python
Requires:	nodejs >= 22.24.0

%description
Ghost is a publishing platform for blogs, newsletters, and membership
sites. This package runs the Ghost server with the distribution Node,
SQLite, and libvips. It does not install ghost-cli, and it does not
keep a private copy of Node, SQLite, or libvips.

The service listens on 127.0.0.1:2368 and stores its data in
/var/lib/ghost. It is not started until an administrator enables it.
See the installation notes.

%package nginx
Summary:	nginx site for Ghost
Group:		System/Servers
Requires:	nginx
Requires:	%{name} = %{EVRD}

%description nginx
nginx site that proxies to Ghost on 127.0.0.1:2368.
The site is installed disabled. Ghost's url setting has to be the
public address of this site before it is enabled.

%prep
set -e
%autosetup -c -N -n ghost-%{version} -p1
%autopatch -p1 -M 1
tar -xf %{SOURCE1}
%autopatch -p1 -m 2
grep -q 'pkg-config --libs sqlite3' node_modules/.pnpm/better-sqlite3@13.2.0/node_modules/better-sqlite3/binding.gyp
grep -q "require('sharp')" core/server/services/media-inliner/index.js
test -L node_modules/sharp

%build
set -eo pipefail
node -p 'process.version + " abi " + process.versions.modules'
unset SHARP_IGNORE_GLOBAL_LIBVIPS
export SHARP_FORCE_GLOBAL_LIBVIPS=1
export CC=clang
export CXX=clang++
node_gyp=/usr/lib/node_modules/npm/node_modules/node-gyp/bin/node-gyp.js
test -f "$node_gyp"
sharpdir=$(find node_modules/.pnpm -type d -path '*/node_modules/sharp' -print -quit)
sqlitedir=$(find node_modules/.pnpm -type d -path '*/node_modules/better-sqlite3' -print -quit)
test -n "$sharpdir"
test -n "$sqlitedir"
rm -rf "$sqlitedir/build" "$sqlitedir/prebuilds" "$sharpdir/src/build"
find "$sqlitedir" "$sharpdir" -name '*.node' -delete
rm -f "$sqlitedir/deps/download.sh"
(
	cd "$sqlitedir"
	node "$node_gyp" rebuild --release --nodedir=/usr
)
(
	cd "$sharpdir"
	node "$node_gyp" rebuild --release --nodedir=/usr --directory=src
)
find "$sqlitedir/build" -name better_sqlite3.node -print -quit | grep -q .
find "$sharpdir/src/build" -name 'sharp-*.node' -print -quit | grep -q .

%install
set -eo pipefail
install -d %{buildroot}%{appdir}
cp -a package.json index.js loggingrc.js MigratorConfig.mjs core node_modules \
	%{buildroot}%{appdir}/
install -d %{buildroot}%{appdir}/content/themes
cp -a content/themes/casper content/themes/source \
	%{buildroot}%{appdir}/content/themes/
for theme in casper source; do
	rm -rf %{buildroot}%{appdir}/content/themes/$theme/.github
	rm -f %{buildroot}%{appdir}/content/themes/$theme/AGENTS.md \
		%{buildroot}%{appdir}/content/themes/$theme/pnpm-workspace.yaml \
		%{buildroot}%{appdir}/content/themes/$theme/renovate.json \
		%{buildroot}%{appdir}/content/themes/$theme/.gitattributes \
		%{buildroot}%{appdir}/content/themes/$theme/gulpfile.js
done
# Test suites and sourcemaps are not used at runtime. A few tests are
# executable scripts, which rpm would turn into dependencies.
find %{buildroot}%{appdir}/node_modules -depth -type d \
	\( -name test -o -name tests -o -name __tests__ -o -name .github \) \
	-exec rm -rf {} +
find %{buildroot}%{appdir} -name '*.map' -delete
# node-gyp's obj.target copies are not what Node loads.
# -depth so find does not walk a directory it just deleted.
find %{buildroot}%{appdir} -depth -type d -name obj.target -exec rm -rf {} +
# bare-* ships Android prebuilds linked to Bionic. Their DT_NEEDED
# entries are unversioned libc.so, libdl.so and libm.so. The ELF
# dependency generator turns those into Requires that cooker cannot
# install. Linux loads prebuilds/%{ghost_prebuild} only.
find %{buildroot}%{appdir}/node_modules -type d -path '*/prebuilds/*' \
	! -name '%{ghost_prebuild}' -prune -exec rm -rf {} +
find %{buildroot}%{appdir} -name '*.o' -delete
find %{buildroot}%{appdir} \( -name '*~' -o -name '*.bak' -o -name '*.orig' -o -name '*.rej' \) -delete
# rpmlint rejects "#!/usr/bin/env node". The distro node is /usr/bin/node.
if grep -r -l -I -Z -E '^#! ?/usr/bin/env node|^#!/usr/bin/env bash|^#!/usr/bin/env zsh|^#!/bin/zsh|^#!/usr/bin/env ruby' \
	%{buildroot}%{appdir} > %{_builddir}/ghost-shebangs; then
	xargs -0r sed -i \
		-e '1s|^#!/usr/bin/env node|#!/usr/bin/node|' \
		-e '1s|^#! /usr/bin/env node|#!/usr/bin/node|' \
		-e '1s|^#!/usr/bin/env bash|#!/usr/bin/bash|' \
		-e '1s|^#!/usr/bin/env zsh|# not used at runtime|' \
		-e '1s|^#!/bin/zsh|# not used at runtime|' \
		-e '1s|^#!/usr/bin/env ruby|# not used at runtime|' \
		< %{_builddir}/ghost-shebangs
fi
bad=$(find %{buildroot}%{appdir} -type f ! -type l -print0 | xargs -0r awk 'FNR==1 { if ($0 ~ /^#! ?\/usr\/bin\/env (node|ruby|zsh)/) print FILENAME; nextfile }')
if [ -n "$bad" ]; then
	printf '%s\n' "$bad"
	exit 1
fi
if grep -r -l -I -Z '^# not used at runtime' %{buildroot}%{appdir} > %{_builddir}/ghost-noshebang; then
	xargs -0r chmod a-x < %{_builddir}/ghost-noshebang
fi

ln -s %{_sysconfdir}/ghost/config.production.json %{buildroot}%{appdir}/config.production.json
install -d %{buildroot}%{_sysconfdir}/ghost
install -m 0640 %{SOURCE2} %{buildroot}%{_sysconfdir}/ghost/config.production.json
cp -p %{SOURCE3} .

install -d %{buildroot}%{_sysusersdir}
cat > %{buildroot}%{_sysusersdir}/ghost.conf << 'EOF'
u ghost - "Ghost" /var/lib/ghost /usr/sbin/nologin
EOF

install -d %{buildroot}/var/lib/ghost/content/data
install -d %{buildroot}/var/lib/ghost/content/images
install -d %{buildroot}/var/lib/ghost/content/files
install -d %{buildroot}/var/lib/ghost/content/media
install -d %{buildroot}/var/lib/ghost/content/public
install -d %{buildroot}/var/lib/ghost/content/logs
install -d %{buildroot}/var/lib/ghost/content/themes
install -d %{buildroot}/var/lib/ghost/content/settings

install -d %{buildroot}%{_tmpfilesdir}
cat > %{buildroot}%{_tmpfilesdir}/ghost.conf << EOF
d /var/lib/ghost 0750 ghost ghost -
d /var/lib/ghost/content 0750 ghost ghost -
d /var/lib/ghost/content/data 0750 ghost ghost -
d /var/lib/ghost/content/images 0750 ghost ghost -
d /var/lib/ghost/content/files 0750 ghost ghost -
d /var/lib/ghost/content/media 0750 ghost ghost -
d /var/lib/ghost/content/public 0750 ghost ghost -
d /var/lib/ghost/content/logs 0750 ghost ghost -
d /var/lib/ghost/content/themes 0750 ghost ghost -
d /var/lib/ghost/content/settings 0750 ghost ghost -
L /var/lib/ghost/content/themes/casper - - - - %{appdir}/content/themes/casper
L /var/lib/ghost/content/themes/source - - - - %{appdir}/content/themes/source
z %{_sysconfdir}/ghost/config.production.json 0640 root ghost -
EOF

install -d %{buildroot}%{_unitdir}
cat > %{buildroot}%{_unitdir}/ghost.service << EOF
[Unit]
Description=Ghost publishing platform
After=network.target

[Service]
Type=simple
User=ghost
Group=ghost
WorkingDirectory=%{appdir}
Environment=NODE_ENV=production
Environment=HOME=/var/lib/ghost
ExecStart=/usr/bin/node index.js
Restart=on-failure
RestartSec=3
TimeoutStartSec=180
LimitNOFILE=65535
UMask=0027
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=/var/lib/ghost

[Install]
WantedBy=multi-user.target
EOF

install -d %{buildroot}%{_sysconfdir}/nginx/sites-available
cat > %{buildroot}%{_sysconfdir}/nginx/sites-available/ghost.conf << 'EOF'
# Disabled until an administrator links this file into sites-enabled.
# Set Ghost's url to the public address of this server_name first.
map $http_upgrade $ghost_connection_upgrade {
	default upgrade;
	'' close;
}

server {
	listen 80;
	listen [::]:80;
	server_name ghost.*;

	client_max_body_size 50m;

	location / {
		proxy_pass http://127.0.0.1:2368;
		proxy_http_version 1.1;
		proxy_set_header Host $http_host;
		proxy_set_header X-Real-IP $remote_addr;
		proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
		proxy_set_header X-Forwarded-Proto $scheme;
		proxy_set_header Upgrade $http_upgrade;
		proxy_set_header Connection $ghost_connection_upgrade;
		proxy_read_timeout 3600s;
	}
}
EOF

%check
set -eo pipefail
python -m json.tool %{SOURCE2} >/dev/null
cd %{buildroot}%{appdir}
# The source tree still has these links. clean_files used to delete them
# from the install root because the link name is core.
find %{_builddir}/ghost-%{version}/node_modules -type l -name core -printf '%%P\n' > %{_builddir}/ghost-core-links
while IFS= read -r rel; do
	if [ ! -e "node_modules/$rel" ]; then
		printf 'missing %s\n' "node_modules/$rel"
		exit 1
	fi
done < %{_builddir}/ghost-core-links
preset=$(find node_modules/.pnpm -type d -path '*/node_modules/@otplib/preset-default' -print -quit)
test -n "$preset"
node -e 'require(require("path").resolve(process.argv[1])); console.log("otplib ok");' "$preset"
node -e 'const Database = require("better-sqlite3"); const db = new Database(":memory:"); const row = db.prepare("select sqlite_version() as v").get(); if (!row.v) process.exit(1); console.log("sqlite", row.v); const sharp = require("sharp"); if (!sharp.versions || !sharp.versions.vips) process.exit(1); console.log("sharp", JSON.stringify(sharp.versions));'
node -e 'const sharp = require("sharp"); sharp({create:{width:8,height:8,channels:3,background:"red"}}).heif({compression:"av1"}).toBuffer().then(function (buf) { return sharp(buf).jpeg().toBuffer(); }).then(function (jpeg) { if (jpeg.length < 20) process.exit(1); console.log("avif-jpeg", jpeg.length); }).catch(function (err) { console.error(err); process.exit(1); });'
sqlnode=$(find . -name better_sqlite3.node -print -quit)
sharpnode=$(find . -name 'sharp-*.node' -print -quit)
# Do not pipe ldd into grep -q. pipefail turns grep's early SIGPIPE into
# a failed check even when the libraries are present.
ldd "$sqlnode" > %{_builddir}/ghost-ldd-sql 2>&1 || true
ldd "$sharpnode" > %{_builddir}/ghost-ldd-sharp 2>&1 || true
grep -q 'libsqlite3.so.0' %{_builddir}/ghost-ldd-sql
grep -q 'libvips-cpp.so.42' %{_builddir}/ghost-ldd-sharp
if grep -q 'not found' %{_builddir}/ghost-ldd-sql %{_builddir}/ghost-ldd-sharp; then
	cat %{_builddir}/ghost-ldd-sql %{_builddir}/ghost-ldd-sharp
	exit 1
fi

%files
%license LICENSE
%doc README.md README.install.md
%{appdir}
%dir %attr(0750,ghost,ghost) /var/lib/ghost
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/data
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/images
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/files
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/media
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/public
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/logs
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/themes
%dir %attr(0750,ghost,ghost) /var/lib/ghost/content/settings
%dir %{_sysconfdir}/ghost
%attr(0640,root,ghost) %config(noreplace) %{_sysconfdir}/ghost/config.production.json
%{_unitdir}/ghost.service
%{_sysusersdir}/ghost.conf
%{_tmpfilesdir}/ghost.conf

%files nginx
%config(noreplace) %{_sysconfdir}/nginx/sites-available/ghost.conf
