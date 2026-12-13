#!/bin/bash
#
#Created 01.05.2024 by S. Uzunyan
#
#ANONYMIZED (per CLAUDE.md "Development Rules": all committed files must be
#anonymized):
#  - The default alert e-mail below was replaced with the placeholder
#    admin@example.com (original: the site admin e-mail). On live systems set
#    the real recipient with -e ADDR or the EMAIL environment variable.
#  - The author's e-mail contact was removed from the "Created" line above.
#
#A wrapper to denyhostt software, relyes on the denyhost policies
#Searches for wanna-be intruders in /etc/hosts.deny and block them with iptables
#Note!!! : script is about to directly change /etc/sysconfig/iptables file
#Enjoy responsibly.
#
#To operate properly the /etc/sysconfig/iptables *must* contain 3 lines below
#===============================
#Set nicadd-acesss-rules below
#===============================
#This lines should be inserted right before block of access rules
#The new blocking rules will be added right before and the saved access
#rules will be written after them
#
#Usage:
#   system_shield.sh [-d IPBKPDIR] [-e EMAIL] [-t THRESHOLD] [-i FILE] [-h]
#     -d DIR    backup directory for iptables configs (IPBKPDIR)
#     -e ADDR   e-mail address for alerts (EMAIL)
#     -t NUM    alert threshold, new attackers (ATTEMPT_THRH)
#     -i FILE   iptables config file to update (IPTABLES)
#     -h        show help
#   The IPBKPDIR, EMAIL, ATTEMPT_THRH and IPTABLES environment variables are
#   honored when the matching flag is not given.
#
#Dependencies:
#   - bash, coreutils, grep, awk, sed, sort, uniq, wc, head, tail
#   - iptables (for iptables-restore --test) and the iptables service
#   - mailx (alert e-mails)
#   - /etc/hosts.deny entries written by DenyHosts ("sshd: <ip>" lines)
#   - /etc/sysconfig/iptables.<host>.orig base config containing the
#     "default-acesss-rules" signature
#   - root privileges

usage() {
    cat <<EOF
Usage: $0 [-d IPBKPDIR] [-e EMAIL] [-t THRESHOLD] [-i FILE] [-h]

Blocks the SSH intruders listed by DenyHosts in /etc/hosts.deny with
iptables DROP rules, after backing up and validating the firewall config.

Options:
  -d DIR      backup directory for iptables configs (IPBKPDIR)
              default: /home/admin/ipTBlogs
  -e ADDR     e-mail address for alerts (EMAIL)
              default: site admin address (see script)
  -t NUM      number of new attackers that triggers an alert e-mail (ATTEMPT_THRH)
              default: 500
  -i FILE     iptables config file to update (IPTABLES)
              default: /etc/sysconfig/iptables
  -h          show this help and exit

Environment: IPBKPDIR, EMAIL, ATTEMPT_THRH and IPTABLES are honored when the
corresponding flag is not given.

Must be run as root.
EOF
}

#--- configurable settings (flag > environment > default) ------------------
IPBKPDIR="${IPBKPDIR:-/home/admin/ipTBlogs}"
EMAIL="${EMAIL:-admin@example.com}"
LOGFILE="/var/log/secure"
IPTABLES="${IPTABLES:-/etc/sysconfig/iptables}"
ATTEMPT_THRH="${ATTEMPT_THRH:-500}"
HNAME="$(hostname -s)"
DEFAULT_ACCESS_RULES_SIGNATURE="default-acesss-rules"
#--- -----------------------------------------------------------------------

while getopts ":d:e:t:i:h" opt; do
    case $opt in
        d) IPBKPDIR="$OPTARG" ;;
        e) EMAIL="$OPTARG" ;;
        t) ATTEMPT_THRH="$OPTARG" ;;
        i) IPTABLES="$OPTARG" ;;
        h) usage; exit 0 ;;
        \?) echo "Invalid option: -$OPTARG" >&2; usage; exit 1 ;;
        :) echo "Option -$OPTARG requires an argument" >&2; usage; exit 1 ;;
    esac
done

case "$ATTEMPT_THRH" in
    ''|*[!0-9]*) echo "Error: threshold (-t) must be a non-negative integer (got: '$ATTEMPT_THRH')" >&2; exit 1 ;;
esac

if [ "$(id -u)" -ne 0 ]; then
    echo "Error: must be run as root (updates $IPTABLES and the firewall)." >&2
    exit 1
fi

DATE="$(date | sed 's/:/ /g' | awk '{print $2$3"_"$4_$5_$6}')"
SHIELD_LOGFILE="/tmp/system_shield_$HNAME_$DATE.log"
SHIELD_RPFILE="/tmp/system_shield_$HNAME_$DATE.txt"
if [ -f  $SHIELD_LOGFILE ]; then /bin/rm -f $SHIELD_LOGFILE; fi
if [ -f  $SHIELD_RPFILE ];  then /bin/rm -f $SHIELD_RPFILE; fi

touch  $SHIELD_LOGFILE
if [ ! -d "$IPBKPDIR" ]; then /bin/mkdir -p "$IPBKPDIR"; fi
#IPTABLES_BASE holds the current working metis filtering rules
IPTABLES_BASE="/etc/sysconfig/iptables.${HNAME}.orig"
IPTABLES_LAST="$IPBKPDIR/iptables_${HNAME}_last"
IPTABLES_BKP="$IPBKPDIR/iptables_${HNAME}_bkp"
IPTABLES_NEW="/tmp/iptables_tmp_$HNAME"
INTRUDERS_LIST_TMP="/tmp/intruder_list_tmp_$HNAME"
#
if [ -f $IPTABLES_NEW ]; then /bin/rm -f $IPTABLES_NEW;  fi;
#
touch $IPTABLES_NEW
/bin/cp -rfvp "$IPTABLES" "$IPTABLES_BKP"
/bin/cp -rfvp "$IPTABLES" "$IPTABLES_LAST"
#
if [ -f  $INTRUDERS_LIST_TMP ]; then /bin/rm -f $INTRUDERS_LIST_TMP; fi
#Extract wanna-be intruders from /etc/hosts.deny
grep sshd: /etc/hosts.deny | grep Deny  | awk  '{print $NF}' | sort | uniq -u >>  $INTRUDERS_LIST_TMP
#
NATTACKS="$(cat $INTRUDERS_LIST_TMP | wc -l)"
ALL_INTRUDERS="$(cat $INTRUDERS_LIST_TMP | sort | uniq -u)"
#
#Wanna be intruders will be added after "# Drop wanna-be intruders (do not edit)" line
cat $IPTABLES_BASE | grep $DEFAULT_ACCESS_RULES_SIGNATURE > /dev/null
if [[ $? -eq 0 ]]; then
  start_default_rules="$(grep -n $DEFAULT_ACCESS_RULES_SIGNATURE $IPTABLES_BASE | sed 's/\:/ /' | awk '{print $1}')"
  let  nstartlines=$start_default_rules-2;
else
  echo "Warning:: $DEFAULT_ACCESS_RULES_SIGNATURE signature not found in $IPTABLES_BASE, exit"
  exit 0;
fi
#
head -$nstartlines $IPTABLES_BASE >> $IPTABLES_NEW
#
echo "#Added on $DATE " >>  $IPTABLES_NEW ;
echo "Searching for new intruders :: " >> $SHIELD_LOGFILE
#
for intruder in ${ALL_INTRUDERS}; do
   echo "-A RH-Firewall-1-INPUT -s  $intruder   -j DROP " >>  $SHIELD_LOGFILE
   echo "-A RH-Firewall-1-INPUT -s  $intruder   -j DROP " >>  $IPTABLES_NEW
done
#
NATTACKS_UNC="$(cat $IPTABLES_NEW $IPTABLES_LAST | grep DROP | sort | uniq -u | wc -l)"
#Will be added beforeSet nicadd-acesss-rules  line
#prepare
let nlines_iptables="$(cat $IPTABLES_BASE | wc -l)"
let nendlines=$nlines_iptables-$start_default_rules+2;
echo "nendlines=$nendlines"
tail -$nendlines $IPTABLES_BASE >> $IPTABLES_NEW
ls -ltrh $IPTABLES_NEW
#test new iptables
/sbin/iptables-restore --test  $IPTABLES_NEW >>/dev/null 2>&1
if [ $? -eq 0 ]; then
 /bin/cp -rfp  $IPTABLES_NEW $IPTABLES
 /bin/rm -f $IPTABLES_NEW;
 chmod 0600 $IPTABLES
 cat $IPTABLES
 service iptables restart
 echo "Intrusion check on $(date) at $HOSTNAME ::"
 echo "Blocking $NATTACKS attackers (change by $NATTACKS_UNC since last check) "
 if [  $NATTACKS -ge $ATTEMPT_THRH ]; then
     echo "Attention!! System_shield at $HOSTNAME:: blocked $NATTACKS new attackers"
     mailx -s "Attention!! - System_shield at $HOSTNAME:: blocked $NATTACKS new attackers" < $SHIELD_LOGFILE   $EMAIL
 fi
else
 echo "Iptables modification error; running old configuration"
   mailx -s "Critical:: system_shield  failed iptables at $HOSTNAME" < $IPTABLES_NEW   $EMAIL
fi
#
if [ -f  $SHIELD_LOGFILE ]; then /bin/rm -f $SHIELD_LOGFILE; fi
if [ -f  $SHIELD_RPFILE ];  then /bin/rm -f $SHIELD_RPFILE; fi
