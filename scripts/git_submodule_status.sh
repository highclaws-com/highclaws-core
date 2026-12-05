git submodule foreach --recursive --quiet '
	tput setaf 6;
	echo -e "submodule [${displaypath}]";
	tput sgr0;
	if [ -n "$(git status --porcelain)" ]; then
		git status;
	fi;
	if git rev-parse --verify origin/deploy >/dev/null 2>&1; then
		deploy_gap=$(git rev-list --count origin/deploy..HEAD);
		if [ $deploy_gap -gt 0 ]; then
			git log origin/deploy~1..HEAD --oneline;
		fi;
	fi;
'
