# tldraw office

join `https://tldraw.chancey.dev` from the desktop app or open it in a browser on
the internal network. the server uses network access as its access boundary.
anyone who can reach it can use the workspace without signing in.

request a [server license](https://office.tldraw.com/license) and add it under
`License key…` in the workspace menu. the workspace is read-only until a valid
key is installed.

the `tldraw-office` pvc holds the workspace, settings, and license. volsync
backs up the pvc. see the [upstream operations guide](https://office.tldraw.com/docs/operations)
for file-level backups and recovery.
