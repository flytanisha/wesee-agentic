# Python
python3.13 -m venv venv13

# Create requirements file
pip freeze > requirements.txt

# Git setup
rm -rf .git
pip install -r requirements.txt
git init
git status
git add .
git commit -m "Initial commit"
git push -u origin main
git remote -v
git remote add origin <REMOTE_URL>

# Git commands when PAT expires
# run these commands to reset credential helper and set it to osxkeychain
git config --global --unset-all credential.helper
git config --system --unset-all credential.helper 2>/dev/null
git config --global credential.helper osxkeychain

# retry push
username - your github username
token - your new PAT


# to deploy on code engine
-- create openapi.json file
1. dockerize
2. push to git
3. ssh-keygen -f ./keyname
    # to copy file to clipboard
    cat ./key | pbcopy
    
4. steps to deploy on code engine
5. add servers path in openapi.json with the link for code engine deployment there

# FastAPI 
uvicorn file:function --reload --port 8000
lsof -i :8000
kill -9 < PID >

# python versions on system
python3 --version
python3.11 --version
brew install python@3.13
alias docker-compose=podman-compose

# dev orchestrate | ADK : require python less than 14 : podman-compose should work
pip install ibm-watsonx-orchestrate
orchestrate server start -e <path-.env-file> # takes time to start
orchestrate env activate local
http://localhost:4321/docs - orchestrate swagger will be available here
orchestrate start chat
orchestrate chat stop # not working as it is doing docker-compose down but i dont have docker-compose installed
orchestrate server stop 

# the project must be deployed on orchestrate before importing openapi file to orchestrate

orchestrate tools import -k openapi -f <path-to-your-file.json>

# Docker commands
# make sure podman is installed and running
podman build -t hr-learning . # hr-learning is the image name & . means current directory & -t means tag
podman run -p 8000:8000 hr-learning

# wx.o ADK
pip install --upgrade ibm-watsonx-orchestrate
orchestrate env add -n <environment-name> -u <service-instance-url> --type ibm_iam --activate
orchestrate env activate <environment-name>

orchestrate tools import -k python -f my-tool.py -r requirements.txt -a app1 -a app2
orchestrate tools import -k python -f my_tool_folder/my_tool.py --package-root my_tool_folder -r requirements.txt
orchestrate tools remove -n <your-tool-name>


orchestrate env add -n ccil-new -u https://api.us-south.watson-orchestrate.cloud.ibm.com/instances/894d1e40-6ed0-42df-bbca-411edc861b95 --type ibm_iam --activate

orchestrate tools import -k python -f dispatcher_agent/fetch_doc.py --package-root dispatcher_agent -r dispatcher_agent/requirements.txt
orchestrate tools import -k python -f dispatcher_agent/send_email.py --package-root dispatcher_agent -r dispatcher_agent/requirements.txt
orchestrate tools import -k python -f analytics_agent_debt/text_to_query.py --package-root analytics_agent_debt -r analytics_agent_debt/requirements.txt
orchestrate env add -n wesee2 -u https://api.ca-tor.watson-orchestrate.cloud.ibm.com/instances/ad6ea57a-95e9-45e1-8364-33a1cc17d0f3 --type ibm_iam --activate

LnW2ATdhimJu9Q3ODDWrp0BwO7-akCi8m53VwkbDcgjP