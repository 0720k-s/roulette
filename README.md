# 漫画ルーレット Discord Bot

## 概要

指定スレッド（テキストチャンネル）内の投稿データとリアクション情報をPostgreSQLで管理し、  
パネル上のボタンから「ランダム」「あとで読む」「お気に入り」などの絞り込みで投稿を紹介するDiscord Botです。  
（例：`漫画ルーレット`パネル）

- **投稿・リアクション管理を全てDBに保存し、高速なフィルタ・再抽選が可能**
- **リアクション除外やユーザーごとのおすすめも実装しやすい設計**
- **Discord上のパネルから直感的に利用可能**

## 必要なもの

- Discord Botトークン
- PostgreSQLデータベース
- `.env`ファイル

## インストール

1. **リポジトリのクローン**

    ```bash
    git clone https://github.com/yourusername/roulette-bot.git
    cd roulette-bot
    ```

2. **パッケージのインストール**

    ```bash
    pip install -r requirements.txt
    ```

3. **.envファイルの作成**  
   ルートディレクトリに `.env` ファイルを作り、下記を記入：

    ```env
    DISCORD_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    DATABASE_URL=postgresql://user:password@host:port/dbname
    THREAD_ID=1234567890123456789    # 投稿を管理したいテキストチャンネルのID
    DEBUG_MODE=False
    ```

## 使い方

1. **Botを起動**

    ```bash
    python main.py
    ```

2. **管理者が `/panel` コマンドを送信すると、専用パネルが出現**  
   各種ボタンで「ランダム」「あとで読む」など自分好みの投稿をDiscord内で紹介します。

3. **リアクション管理も自動でDBに反映**  
   ボタン抽選や履歴照会の精度が向上します。

## 主な機能

- 投稿とリアクション情報のDB自動保存
- ボタンによる投稿紹介（ランダム、あとで読む、お気に入り等）
- 前回選んだ人を自動で除外（同じ作者ばかり当たらない工夫）
- 管理用コマンド／ログ出力

## 注意

- PostgreSQLデータベースは事前に作成しておいてください
- Discord Botには**メッセージ閲覧・リアクション管理権限**が必要です
- `.env`に設定漏れがあると起動しません

## ライセンス

MIT License（またはご希望に合わせて記入）

---

### 作者

しゅん K
