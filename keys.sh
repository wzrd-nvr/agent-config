#!/bin/zsh
# Stores the API keys listed in keys.txt in ~/.agent-keys, which ~/.zshrc sources.
#   zsh keys.sh         ask for every listed key this machine doesn't have yet
#   zsh keys.sh NAME    replace one key, e.g. after rotating it
set -e
repo=${0:A:h}
store=~/.agent-keys
only=$1

umask 077
touch $store
chmod 600 $store
grep -qF '.agent-keys' ~/.zshrc 2>/dev/null \
  || echo '[ -f ~/.agent-keys ] && source ~/.agent-keys' >> ~/.zshrc

found=
while read -r name url description; do
  [[ -z $name || $name == \#* ]] && continue
  [[ -n $only && $name != $only ]] && continue
  found=1
  if [[ -z $only ]] && grep -q "^export $name=" $store; then
    continue
  fi

  if [[ -z $only && -n ${(P)name} ]]; then
    value=${(P)name}
    echo "$name: copied from current environment"
  else
    echo "$name: $description ($url)"
    read -s "value?Paste key (hidden, Enter to skip): " </dev/tty
    echo
  fi
  if [[ -z $value ]]; then
    echo "Skipped $name"
    continue
  fi

  sed -i '' "/^export $name=/d" $store
  printf 'export %s=%s\n' "$name" "$value" >> $store
  unset value
  echo "Saved $name"
done < $repo/keys.txt

if [[ -n $only && -z $found ]]; then
  echo "$only is not listed in keys.txt; add it there first."
  exit 1
fi
echo "Open a new terminal, or run: source ~/.agent-keys"
