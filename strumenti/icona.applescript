-- L'icona dell'app: clic per aprire, Esci per spegnere. La crea strumenti/crea_app.sh.
property cartella : "@CARTELLA@"

on comando(azione)
	do shell script "/bin/bash " & quoted form of (cartella & "/strumenti/app.sh") & " " & azione
end comando

on apri()
	try
		comando("apri")
	on error messaggio
		activate
		display dialog messaggio with title "I miei allenamenti" buttons {"OK"} default button 1 with icon caution
	end try
end apri

on run
	apri()
end run

on reopen
	apri()
end reopen

on quit
	try
		comando("spegni")
	end try
	continue quit
end quit
