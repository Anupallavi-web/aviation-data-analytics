#!/usr/bin/env bash
set -euo pipefail

version="3.5.0"
install_dir="$HOME/hadoop-$version"
archive="$HOME/hadoop-$version.tar.gz"
base_url="https://dlcdn.apache.org/hadoop/common/hadoop-$version"
expected_sha512="04ab94496cc00c8b7a28d03f6308eff8d2a4e7f37a9da5e8e086e4d6fc990e7a94d661908f6a6136039536efb362614b8aecdef185b5fb8ed588f0b152c7aa16"

configure_java() {
    local java_home env_file
    java_home="$(dirname "$(dirname "$(readlink -f "$(command -v java)")")")"
    env_file="$install_dir/etc/hadoop/hadoop-env.sh"
    if ! grep -Fqx "export JAVA_HOME=$java_home" "$env_file"; then
        printf '\nexport JAVA_HOME=%q\n' "$java_home" >> "$env_file"
    fi
}

if [[ -x "$install_dir/bin/hadoop" ]]; then
    configure_java
    echo "Hadoop $version is already installed at $install_dir"
    exit 0
fi

sudo apt-get update
sudo apt-get install -y openjdk-17-jre-headless curl

if [[ -e "$archive" ]]; then
    echo "A Hadoop download file already exists in $HOME; move it before rerunning setup." >&2
    exit 1
fi

curl --fail --location --retry 3 "$base_url/hadoop-$version.tar.gz" --output "$archive"

actual_sha512="$(sha512sum "$archive" | cut -d' ' -f1)"
if [[ "$actual_sha512" != "$expected_sha512" ]]; then
    echo "Hadoop archive checksum mismatch; refusing to install." >&2
    exit 1
fi

if [[ -e "$install_dir" ]]; then
    echo "Install path already exists: $install_dir" >&2
    exit 1
fi
tar -xzf "$archive" -C "$HOME"
configure_java
rm "$archive"

echo "Hadoop $version installed and checksum verified."
echo "The dashboard will detect it from Windows via WSL."
