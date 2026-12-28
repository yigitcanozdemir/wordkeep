#!/bin/sh
# Turns a folder with our package into a package source: apt reads the signed list, and the list names the package and its checksum.
# These files go into every stable release, so the newest one is always where the installed app looks (packaging/wordkeep.sources).
# Usage: packaging/apt-index.sh <folder> <tag> <fingerprint of the key that signs>
set -eu
cd "$1"
rm -f Packages Release InRelease
# The list is found at the newest release, but the package at its own, which stays when a newer one comes.
apt-ftparchive packages . | sed "s|^Filename: \./|Filename: download/$2/|" > Packages
[ "$(grep -c '^Package: ' Packages)" = 1 ] || { echo "One package belongs in $1" >&2; exit 1; }
# These names never change: apt stops and asks people when they do.
apt-ftparchive -o APT::FTPArchive::Release::Origin=Wordkeep -o APT::FTPArchive::Release::Label=Wordkeep -o APT::FTPArchive::Release::Suite=stable \
    -o APT::FTPArchive::Release::Architectures=amd64 release . > ../Release.new
mv ../Release.new Release
gpg --quiet --local-user "$3!" --digest-algo SHA512 --clearsign --output InRelease Release
rm Release
