#!/usr/bin/env python3
"""Builds TEMRover_Field_Guide.pdf: SSH to the LattePanda, deploy the dashboard and Loupe link, GS18 RTK.

Edit the text below and run:  python3 make_guide.py
No passwords or logins belong in this file: the repository is public.
"""
import os

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (CondPageBreak, KeepTogether, PageBreak, Paragraph, Preformatted, SimpleDocTemplate,
                                Spacer, Table, TableStyle)

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'TEMRover_Field_Guide.pdf')
UPDATED = '8 December 2026'

# DejaVu covers arrows and symbols; its mono face copies cleanly out of the PDF into a terminal
FONTS = '/usr/share/fonts/truetype/dejavu/'
pdfmetrics.registerFont(TTFont('Sans', FONTS + 'DejaVuSans.ttf'))
pdfmetrics.registerFont(TTFont('Sans-Bold', FONTS + 'DejaVuSans-Bold.ttf'))
pdfmetrics.registerFont(TTFont('Mono', FONTS + 'DejaVuSansMono.ttf'))
pdfmetrics.registerFontFamily('Sans', normal='Sans', bold='Sans-Bold', italic='Sans', boldItalic='Sans-Bold')

INK, MUTED, RULE = colors.HexColor('#1f2328'), colors.HexColor('#59636e'), colors.HexColor('#d1d9e0')
LAPTOP, PANDA = colors.HexColor('#1e63d6'), colors.HexColor('#1a7f37')
WARN_BG, WARN_EDGE = colors.HexColor('#fff8e6'), colors.HexColor('#d4a72c')
NOTE_BG, NOTE_EDGE = colors.HexColor('#eef4fd'), colors.HexColor('#7aa7e8')

S = {
    'title': ParagraphStyle('title', fontName='Sans-Bold', fontSize=22, leading=27, textColor=INK, spaceAfter=4),
    'sub': ParagraphStyle('sub', fontName='Sans', fontSize=10.5, leading=15, textColor=MUTED, spaceAfter=14),
    'h1': ParagraphStyle('h1', fontName='Sans-Bold', fontSize=15, leading=19, textColor=INK, spaceBefore=6,
                         spaceAfter=6),
    'h2': ParagraphStyle('h2', fontName='Sans-Bold', fontSize=11.5, leading=15, textColor=INK, spaceBefore=10,
                         spaceAfter=4),
    'body': ParagraphStyle('body', fontName='Sans', fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=5,
                           alignment=TA_LEFT),
    'bullet': ParagraphStyle('bullet', fontName='Sans', fontSize=9.5, leading=13.5, textColor=INK, leftIndent=12,
                             bulletIndent=2, spaceAfter=2),
    'label': ParagraphStyle('label', fontName='Sans-Bold', fontSize=7.5, leading=9, spaceAfter=0),
    'code': ParagraphStyle('code', fontName='Mono', fontSize=8.3, leading=11, textColor=INK),
    'box': ParagraphStyle('box', fontName='Sans', fontSize=9, leading=12.5, textColor=INK),
    'cell': ParagraphStyle('cell', fontName='Sans', fontSize=8.6, leading=11.5, textColor=INK),
    'cellmono': ParagraphStyle('cellmono', fontName='Mono', fontSize=8.1, leading=11, textColor=INK),
    'cellhead': ParagraphStyle('cellhead', fontName='Sans-Bold', fontSize=8.6, leading=11.5, textColor=INK),
}
WIDTH = A4[0] - 36 * mm
story = []


def p(text, style='body'):
    story.append(Paragraph(text, S[style]))


def bullets(*items):
    for item in items:
        story.append(Paragraph(item, S['bullet'], bulletText='•'))
    story.append(Spacer(1, 3))


def h1(text):
    story.append(CondPageBreak(60 * mm))
    p(text, 'h1')


def h2(text):
    story.append(CondPageBreak(35 * mm))
    p(text, 'h2')


def code(where, text):
    """A command block. where: 'laptop' or 'panda' (the LattePanda), shown as a coloured label and edge."""
    colour, name = (LAPTOP, 'ON THE LAPTOP') if where == 'laptop' else (PANDA, 'ON THE LATTEPANDA (over SSH)')
    label = Paragraph(f'<font color="{colour.hexval()}">{name}</font>', S['label'])
    block = Table([[label], [Preformatted(text.strip('\n'), S['code'])]], colWidths=[WIDTH])
    block.setStyle(TableStyle([
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f6f8fa')),
        ('LINEBEFORE', (0, 0), (0, -1), 2.2, colour),
        ('LEFTPADDING', (0, 0), (-1, -1), 8), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 3), ('BOTTOMPADDING', (0, 0), (-1, 0), 2),
        ('TOPPADDING', (0, 1), (-1, 1), 5), ('BOTTOMPADDING', (0, 1), (-1, 1), 6),
    ]))
    story.append(KeepTogether([block, Spacer(1, 7)]))


def box(text, kind='note'):
    bg, edge = (WARN_BG, WARN_EDGE) if kind == 'warn' else (NOTE_BG, NOTE_EDGE)
    t = Table([[Paragraph(text, S['box'])]], colWidths=[WIDTH])
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), bg), ('LINEBEFORE', (0, 0), (0, -1), 2.2, edge),
                           ('LEFTPADDING', (0, 0), (-1, -1), 8), ('RIGHTPADDING', (0, 0), (-1, -1), 8),
                           ('TOPPADDING', (0, 0), (-1, -1), 5), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    story.append(KeepTogether([t, Spacer(1, 7)]))


def table(rows, widths, mono_cols=()):
    data = [[Paragraph(c, S['cellhead']) for c in rows[0]]]
    for row in rows[1:]:
        data.append([Paragraph(c, S['cellmono'] if i in mono_cols else S['cell']) for i, c in enumerate(row)])
    t = Table(data, colWidths=[w * WIDTH for w in widths], repeatRows=1)
    t.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, 0), 0.8, INK), ('LINEBELOW', (0, 1), (-1, -1), 0.4, RULE),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LEFTPADDING', (0, 0), (-1, -1), 4),
                           ('RIGHTPADDING', (0, 0), (-1, -1), 4), ('TOPPADDING', (0, 0), (-1, -1), 3),
                           ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
    story.append(t)
    story.append(Spacer(1, 8))


# ---------------------------------------------------------------- title
p('TEMRover field guide', 'title')
p(f'SSH to the LattePanda · update the rover software (dashboard, path log, Loupe link) · '
  f'GS18 RTK base station · EM Loupe dashboard over Ethernet. Updated {UPDATED}.', 'sub')
p('Every grey box is meant to be pasted into a terminal as it is. The label above it says where: '
  f'<font color="{LAPTOP.hexval()}"><b>on the laptop</b></font> or '
  f'<font color="{PANDA.hexval()}"><b>on the LattePanda</b></font> (in an SSH session). '
  'Lines starting with # are comments and are safe to paste. Commands with <b>sudo</b> ask for the '
  'password of that computer; type it yourself.')
box('<b>Never write the GS18 login, Wi-Fi passwords or other secrets into this guide, a script or the '
    'GitHub repositories</b> (they are public). The GS18 login lives only in '
    '<font name="Mono">~/.config/tem-rover/rtk-gs18.env</font> on the LattePanda; step 3.2 types it in.', 'warn')

h2('Names and addresses')
table([
    ['What', 'Value', 'Notes'],
    ['LattePanda user', 'tem-rover', 'the account you SSH into'],
    ['LattePanda over Tailscale', 'temrover-lattepanda-3-delta', 'when both computers have internet'],
    ['LattePanda over the cable', '10.100.239.126', "its Ethernet, 'Wired connection 1'"],
    ['Laptop over the cable', '10.100.239.125', 'set once, step 1.2'],
    ['Rover dashboard', 'http://&lt;lattepanda&gt;:8000', 'camera 8080, rosbridge 9090'],
    ['GS18 Wi-Fi network', 'GS18_3616879', 'open network; LattePanda profile name: gs18'],
    ['GS18 NTRIP caster', '192.168.251.2 : 2101, mount TR', 'LattePanda is 192.168.251.1 on it'],
    ['EM Loupe on the cable', 'loupe-10013.local (169.254.x.x)', 'found by loupe_setup.sh, step 4.2'],
    ['Loupe dashboard', 'http://&lt;lattepanda&gt;:8090', 'also uses port 50800 (live data)'],
    ['Rover code on the LattePanda', '~/workspace/TemRover', 'built into ~/workspace/install'],
], [0.27, 0.36, 0.37], mono_cols=(1,))
p('<font name="Mono">&lt;lattepanda&gt;</font> means <font name="Mono">temrover-lattepanda-3-delta</font> '
  'over Tailscale or <font name="Mono">10.100.239.126</font> over the cable.')

# ---------------------------------------------------------------- 1 SSH
h1('1. Connect to the LattePanda (SSH)')
h2('1.1 Over Tailscale (both computers on the internet)')
p('Works from anywhere while the LattePanda is on UniWireless (or another internet connection) and Tailscale '
  'runs on both. Stops working once the LattePanda switches its Wi-Fi to the GS18 (step 3.3): use the cable then.')
code('laptop', '''
tailscale status | grep -i lattepanda          # should list temrover-lattepanda-3-delta
ssh tem-rover@temrover-lattepanda-3-delta
''')
h2('1.2 Over the Ethernet cable (in the field, no internet needed)')
p('Plug the laptop into the LattePanda\'s Ethernet port (or into the small switch when the Loupe and the Picos '
  'share it). <b>Once per laptop</b>, give the laptop a fixed address on the cable. Find the name of the '
  'laptop\'s cable connection first; it is usually "Wired connection 1".')
code('laptop', '''
nmcli -t -f NAME,TYPE con show | grep ethernet      # name of the cable connection
sudo nmcli con mod "Wired connection 1" ipv4.method manual \\
    ipv4.addresses 10.100.239.125/24 ipv4.gateway "" ipv4.never-default yes
sudo nmcli con up "Wired connection 1"
ping -c 3 10.100.239.126
ssh tem-rover@10.100.239.126
''')
p('On a Mac: System Settings → Network → the Ethernet adapter → Details → TCP/IP → Configure IPv4 '
  '<i>Manually</i>, IP address 10.100.239.125, subnet mask 255.255.255.0, router empty.')
h2('1.3 Optional: log in without typing the password every time')
code('laptop', '''
ls ~/.ssh/id_ed25519.pub || ssh-keygen -t ed25519      # make a key once (Enter for defaults)
ssh-copy-id tem-rover@temrover-lattepanda-3-delta     # or tem-rover@10.100.239.126
''')
box('<b>Several terminals help:</b> one SSH session runs the rover (it stays busy), a second one is for checks '
    'and the stop command. Open each with the same ssh command.')

# ---------------------------------------------------------------- 2 deploy
h1('2. Update the rover software (dashboard, path log, Loupe link)')
p('The rover code is the <b>Autonomous</b> repository (github.com/temrover2026/Autonomous), checked out on the '
  'LattePanda at <font name="Mono">~/workspace/TemRover</font>. This brings in:')
bullets('the dashboard with the GPS, RTK, IMU, Rover and <b>Loupe</b> status pills, the predicted position '
        '("in 3 s") and steering target;',
        'the <b>path log</b>: the real and predicted path saved in <font name="Mono">~/temrover_path_logs</font>, '
        'shown on the map, with the prediction-error plot and a <i>Save summary and plot now</i> button;',
        'the <b>Loupe link</b>: the EM Loupe\'s own dashboard on port 8090;',
        'the GS18 option <font name="Mono">rtk:=gs18</font>.')
box('The commands use the branch <b>rtk-gs18-local</b>. It must be on GitHub first (pushed from the laptop '
    'that has it). When it is merged into main later, set <font name="Mono">BRANCH=main</font> instead.')
h2('2.1 Get the code (keeps any local edits in a stash)')
code('panda', '''
BRANCH=rtk-gs18-local
cd ~/workspace/TemRover
git stash push -m "local edits before update $(date +%F_%H%M)"   # safe if there are none
git fetch https://github.com/temrover2026/Autonomous.git "$BRANCH"
git checkout -B "$BRANCH" FETCH_HEAD
git log --oneline -3
''')
p('First time on a new LattePanda (no <font name="Mono">~/workspace/TemRover</font> yet):')
code('panda', '''
mkdir -p ~/workspace && cd ~/workspace
git clone -b rtk-gs18-local https://github.com/temrover2026/Autonomous.git TemRover
''')
h2('2.2 Build')
code('panda', '''
source /opt/ros/humble/setup.bash
cd ~/workspace
colcon build --symlink-install --packages-up-to scout_navigation
source ~/workspace/install/setup.bash
ros2 pkg executables scout_navigation      # should list path_logger and loupe_link
''')
h2('2.3 Check it')
code('panda', '''
cd ~/workspace/TemRover/scout_navigation
python3 -m pytest -q test/test_prediction.py test/test_loupe_link.py
''')
p('Expect "7 passed". To look at the dashboard without driving (no rover needed), start only the dashboard and '
  'open <font name="Mono">http://&lt;lattepanda&gt;:8000</font> on the laptop; Ctrl+C stops it:')
code('panda', '''
source /opt/ros/humble/setup.bash && source ~/workspace/install/setup.bash
ros2 launch scout_navigation dashboard.launch.py
''')

# ---------------------------------------------------------------- 3 GS18
h1('3. GPS with the GS18 RTK base station')
p('The Leica GS18 stands on a fixed point as the <b>base station</b>. It sends RTK corrections over its own Wi-Fi '
  '(NTRIP caster, mount TR). The LattePanda joins that Wi-Fi, logs in to the caster and passes the corrections to '
  'the rover\'s LG290P GPS, which then reports <b>RTK float</b> (decimetres) and then <b>RTK fixed</b> '
  '(1–2 cm).')
h2('3.1 Set up the base (at the GS18)')
bullets('Tripod over the base point, levelled; power the GS18 on and let it track satellites (a few minutes).',
        'In the GS18\'s settings: <b>base</b> mode, its <b>Wi-Fi hotspot</b> on (GS18_3616879), the '
        '<b>NTRIP caster</b> on, port 2101, mount point <b>TR</b>, with the caster user that is in the env file.',
        'Wi-Fi channel <b>1 or 11</b> if you can choose: the Loupe\'s own Wi-Fi uses channel 6.',
        'The GS18 accepts <b>only one</b> Wi-Fi client: the LattePanda. Keep laptops and phones off its network.')
h2('3.2 Once per LattePanda: Wi-Fi profile and caster login')
p('Skip what already exists. Check with <font name="Mono">nmcli con show gs18</font> and '
  '<font name="Mono">ls -l ~/.config/tem-rover/rtk-gs18.env</font>.')
code('panda', '''
# Wi-Fi profile "gs18": fixed address, never the internet route, only on request
sudo nmcli con add type wifi ifname wlo1 con-name gs18 ssid GS18_3616879 \\
    ipv4.method manual ipv4.addresses 192.168.251.1/24 ipv4.never-default yes \\
    ipv6.method disabled connection.autoconnect no
''')
code('panda', '''
# Caster login: typed, never shown, stored only on the LattePanda (readable by tem-rover only)
mkdir -p ~/.config/tem-rover
read -rp "GS18 caster user: " u; read -rsp "GS18 caster password: " pw; echo
printf 'RTK_USER=%s\\nRTK_PASSWORD=%s\\n' "$u" "$pw" > ~/.config/tem-rover/rtk-gs18.env
chmod 600 ~/.config/tem-rover/rtk-gs18.env; unset u pw
''')
h2('3.3 Switch the LattePanda\'s Wi-Fi to the GS18')
box('<b>Do this over the cable SSH (step 1.2), not Tailscale.</b> The LattePanda has one Wi-Fi radio: joining '
    'the GS18 leaves UniWireless, so the internet, Tailscale and any Tailscale SSH session drop.', 'warn')
code('panda', '''
sudo nmcli con up gs18
ping -c 3 192.168.251.2
timeout 3 bash -c 'exec 3<>/dev/tcp/192.168.251.2/2101' && echo "GS18 caster reachable"
''')
h2('3.4 Start the rover with GS18 RTK')
p('Rover alone (no carts), IMU off, as in the recent tests. The script asks for the sudo password once (it brings '
  'up the CAN bus). It prints the dashboard address and keeps running: leave this terminal open.')
code('panda', '''
cd ~/workspace/TemRover/scout_navigation
ROS_WS=~/workspace ./run.sh field rtk:=gs18 imu:=false payload:=survey.yaml
''')
table([
    ['Option to add', 'When'],
    ['payload:=payload.yaml (or leave payload out)', 'the Tx and Rx carts are towed'],
    ['site:=field_today.yaml', 'another survey site file from the config folder'],
    ['lidar:=false camera:=false', 'the LiDAR or camera is not fitted'],
    ['record:=false', 'no ROS bag recording'],
    ['path_log:=false   loupe:=false', 'turn off the path log or the Loupe link'],
], [0.5, 0.5], mono_cols=(0,))
h2('3.5 Check RTK')
p('On the dashboard (<font name="Mono">http://10.100.239.126:8000</font> over the cable) the pills should turn '
  'green: <b>GPS</b>, then <b>RTK · float</b>, then <b>RTK · fixed</b>. From the terminal (second SSH session):')
code('panda', '''
source /opt/ros/humble/setup.bash && source ~/workspace/install/setup.bash
ros2 topic echo --once --field status.status /gps/fix        # 2 = RTK
ros2 topic echo --once --field position_covariance /gps/fix  # first value < 0.01: fixed
''')
table([
    ['status.status', 'first covariance value', 'Meaning'],
    ['2', 'below 0.01 (σ under 10 cm)', 'RTK fixed: ready to survey'],
    ['2', '0.01 or more', 'RTK float: wait (open sky helps)'],
    ['0', 'any', 'GPS without corrections: check the caster (3.3) and the bridge output'],
    ['-1', 'any', 'no position yet'],
], [0.2, 0.33, 0.47], mono_cols=(0,))
p('After a restart the receiver can take a few minutes before it uses the corrections again. Leave it running.')
h2('3.6 Back to the internet afterwards')
code('panda', '''
sudo nmcli con up UniWireless
''')

# ---------------------------------------------------------------- 4 Loupe
h1('4. EM Loupe dashboard over Ethernet')
p('The EM Loupe (unit 10013) serves its own web dashboard: project, survey mode, data, storage, satellites, '
  'battery and its messages. On the cable it gives itself a <b>169.254.x.x</b> address and announces itself as '
  '<font name="Mono">loupe-10013.local</font> (its <font name="Mono">10.0.0.1</font> address is only on its own '
  'Wi-Fi). The LattePanda forwards the dashboard so the laptop can open it.')
box('<b>The Loupe dashboard controls the real instrument.</b> Buttons pressed there start, stop or change '
    'acquisitions.', 'warn')
h2('4.1 Connect the cable')
p('Loupe Ethernet → LattePanda Ethernet port. The LattePanda has one port: with the laptop cable as well (and '
  'later the Picos), connect them all to the small Ethernet switch.')
h2('4.2 Once: set up the LattePanda for the Loupe')
code('panda', '''
cd ~/workspace/TemRover/scout_navigation
sudo ./loupe_setup.sh
''')
p('It finds the Loupe by name (expect "Found loupe-10013.local at 169.254.…"), adds a second address on the '
  'Loupe\'s network to the Ethernet (the existing address and your SSH stay), checks the dashboard answers and '
  'saves <font name="Mono">~/.config/tem-rover/loupe.conf</font>. If it cannot find the Loupe it listens for '
  '40 s: unplug and replug the Loupe\'s cable when asked. Undo with '
  '<font name="Mono">sudo ./loupe_setup.sh --remove</font>.')
h2('4.3 Open the Loupe dashboard')
bullets('With the rover running (<font name="Mono">./run.sh field</font>, step 3.4): click the <b>Loupe ↗</b> pill '
        'on the rover dashboard, or open <font name="Mono">http://&lt;lattepanda&gt;:8090/</font>.',
        'Without the rover running, start only the Loupe link (Ctrl+C stops it):')
code('panda', '''
source /opt/ros/humble/setup.bash && source ~/workspace/install/setup.bash
ros2 run scout_navigation loupe_link
''')
table([
    ['Loupe pill', 'Meaning'],
    ['Loupe ↗ (green)', 'the Loupe answers: click to open its dashboard'],
    ['Loupe · no reply (red)', 'set up, but no answer: cable, Loupe power, or its address changed (rerun 4.2)'],
    ['Loupe · not set up', 'step 4.2 has not been run on this LattePanda'],
    ['Loupe · port busy', 'port 8090 or 50800 is used by another program on the LattePanda'],
    ['Loupe · off', 'the Loupe link is not running'],
], [0.3, 0.7])
h2('4.4 Alternative: SSH tunnel from the laptop (no forwarder needed)')
p('Read the Loupe\'s address on the LattePanda, then open the tunnel on the laptop with it, and browse to '
  '<font name="Mono">http://127.0.0.1:18090/</font> while the tunnel runs (Ctrl+C closes it). Both ports are '
  'needed: without 50800 the page loads but stays empty.')
code('panda', '''
grep LOUPE_ADDRESS ~/.config/tem-rover/loupe.conf
''')
code('laptop', '''
LOUPE=169.254.38.139          # the address printed above
ssh -N -L 127.0.0.1:18090:$LOUPE:80 -L 127.0.0.1:50800:$LOUPE:50800 \\
    tem-rover@temrover-lattepanda-3-delta
''')

# ---------------------------------------------------------------- 5 day
h1('5. A field day, in order')
table([
    ['#', 'Step', 'Where / section'],
    ['1', 'Set up the GS18 base; power the rover, the LattePanda and the Loupe', 'field, 3.1'],
    ['2', 'Cables: laptop and Loupe to the switch, switch to the LattePanda', '1.2, 4.1'],
    ['3', 'SSH over the cable: ssh tem-rover@10.100.239.126', 'laptop, 1.2'],
    ['4', 'LattePanda Wi-Fi to the GS18; check the caster', 'LattePanda, 3.3'],
    ['5', 'Start the rover: ROS_WS=~/workspace ./run.sh field rtk:=gs18 …', 'LattePanda, 3.4'],
    ['6', 'Dashboard http://10.100.239.126:8000: GPS, RTK · fixed, Rover, Loupe pills green', 'laptop, 3.5'],
    ['7', 'Loupe pill → the Loupe\'s dashboard; set up its acquisition', 'laptop, 4.3'],
    ['8', 'Start survey on the rover dashboard; keep a hand on the emergency stop', 'laptop'],
    ['9', 'Stop (below); copy the logs; Wi-Fi back to UniWireless', '5, 3.6'],
], [0.05, 0.68, 0.27])
h2('Stop everything')
p('Ctrl+C in the terminal that runs <font name="Mono">./run.sh field</font>, or from a second SSH session:')
code('panda', '''
cd ~/workspace/TemRover/scout_navigation && ./run.sh stop
''')
h2('Where the data is saved (on the LattePanda)')
table([
    ['Folder', 'Contents'],
    ['~/temrover_path_logs/&lt;date_time&gt;/', 'real_path.csv, predicted_path.csv, path_log.csv, '
     'prediction_check.csv, summary.txt, paths.png'],
    ['~/temrover_bags/', 'ROS bag of the run (unless record:=false)'],
], [0.42, 0.58], mono_cols=(0,))
p('Copy a run to the laptop (run on the laptop; change the folder name):')
code('laptop', '''
scp -r tem-rover@10.100.239.126:temrover_path_logs/20261208_153825 ~/Downloads/
''')

# ---------------------------------------------------------------- 6 trouble
h1('6. When something does not work')
table([
    ['Problem', 'Try'],
    ['ssh: "Could not resolve hostname" or it hangs', 'Tailscale: is the LattePanda online '
     '(tailscale status)? In the field use the cable address 10.100.239.126.'],
    ['Cable SSH: no ping reply', 'Laptop cable address set (1.2)? Cable in the right port / switch powered? '
     'ip -br addr on the laptop should show 10.100.239.125.'],
    ['RTK stays "none"', 'LattePanda on the gs18 Wi-Fi (nmcli -t -f NAME,DEVICE con show --active)? '
     'Caster check in 3.3. GS18 caster on, mount TR? Env file present (3.2)?'],
    ['RTK float for a long time', 'Open sky for the rover and the base; wait a few minutes after any restart.'],
    ['Dashboard pills grey', 'Is ./run.sh field still running? Reload the page.'],
    ['Loupe pill red', 'Loupe on and cabled? Rerun sudo ./loupe_setup.sh (its 169.254 address can change).'],
    ['Loupe page empty, "Socket closed"', 'Port 50800 not forwarded: use the 8090 link or add it to the '
     'SSH tunnel (4.4).'],
    ['git checkout refuses: local changes', 'Run the git stash line of 2.1 first.'],
], [0.34, 0.66])


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont('Sans', 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, f'TEMRover field guide · {UPDATED}')
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f'{doc.page}')
    canvas.restoreState()


doc = SimpleDocTemplate(OUT, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                        bottomMargin=17 * mm, title='TEMRover field guide', author='TEMRover team',
                        subject='SSH, deploying the dashboard and Loupe link, GS18 RTK')
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print('wrote', OUT)
