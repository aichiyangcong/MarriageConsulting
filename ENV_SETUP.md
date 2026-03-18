# 环境变量设置说明

## 设置 Anthropic API Key

在运行系统之前，需要设置 API key：

### 临时设置（当前终端会话）
```bash
export ANTHROPIC_API_KEY="your-api-key-here"
```

### 永久设置（推荐）

在 `~/.zshrc` 或 `~/.bash_profile` 中添加：
```bash
export ANTHROPIC_API_KEY="your-api-key-here"
```

然后重新加载配置：
```bash
source ~/.zshrc
```

### 验证设置
```bash
echo $ANTHROPIC_API_KEY
```

## 获取 API Key

访问 https://console.anthropic.com/ 获取你的 API key。
