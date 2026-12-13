# Security

This repository is a two-day paid-trial submission. It is meant to be read: if it is
public, that is on purpose, and nothing in it is a production system.

## No credentials are in this repository

The full git history, on every branch and tag, has been scanned for secrets - API keys,
tokens, private keys, `.env` files, basic-auth headers, and URLs with a password in them -
and for the exact values of the keys the author actually holds. None of them appear in the
history, and none are in the working tree.

Keys reach the code only through environment variables, read at run time. `.env.example`
lists the variable names with every value blank. The deployment script reads its token and
its password from files on the machine and never prints them.

## The demo login is not a secret

The hosted demo sits behind one shared login so a reviewer can open it without an account.
That login is deliberately shared, it grants access to a demo with fictional data only, and
the owner can change it at any time. It is not a credential worth protecting, and finding it
is not a vulnerability. Please still do not use the demo to send anything you would not put
on a postcard: speech and text leave the server to the providers the page names.

## What would be a real finding

- a way to read another session's transcript, or a file outside the demo's own directory
- a way past the login to the diagnostics, or a way to make the server run a command
- a committed key that the scan above missed

## Reporting

Open a private security advisory on this repository (Security > Advisories > Report a
vulnerability), or email harshith130602@gmail.com if you would rather not use GitHub. Expect
a reply within a few days. This is a trial submission, not a company, so there is no bounty
and no formal SLA.
