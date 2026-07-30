git config --global user.name "CJ889203";git config --global user.email "270661598@qq.com";git config --global core.autocrlf input;git config --global pull.rebase true;git config --global --list;ssh-keygen -t ed25519 -C "270661598@qq.com";cat ~/.ssh/id_ed25519.pub | clip;Write-Host "公钥已复制到剪贴板，请去GitHub粘贴SSH Key"


ssh -T git@github.com;git init;git add .;git commit -m "feat: Trae项目初始化，Git完整托管";git remote add origin git@github.com:CJ889203/Cliper.git;git push -u origin main