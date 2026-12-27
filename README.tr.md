<p align="center"><img src="assets/banner.tr.svg" alt="Wordkeep. Sen nasıl söylediysen öyle yazar." width="100%"></p>

<p align="center">
  Linux için, herkesin kullanabileceği bir dikte uygulaması.<br>
  Kısayola bas, konuş; söylediklerin imlecin olduğu yere yazılsın.<br>
  Ücretsiz, açık kaynak ve kendi bilgisayarında çalışıyor.
</p>

<p align="center">
  <a href="https://github.com/yigitcanozdemir/wordkeep/actions/workflows/checks.yml"><img src="https://github.com/yigitcanozdemir/wordkeep/actions/workflows/checks.yml/badge.svg" alt="Testler"></a>
  <img src="https://img.shields.io/badge/Linux-GNOME_50-1C1600?logo=gnome&logoColor=white" alt="Linux, GNOME 50">
  <img src="https://img.shields.io/badge/Python-GTK_4-1C1600?logo=python&logoColor=white" alt="Python ve GTK 4">
  <img src="https://img.shields.io/badge/takip-yok-FFD61F?labelColor=1C1600" alt="Takip yok">
  <a href="LICENSE"><img src="https://img.shields.io/badge/lisans-MIT-FFD61F?labelColor=1C1600" alt="MIT lisansı"></a>
</p>

<p align="center">
  <a href="#neden-wordkeep">Neden Wordkeep?</a> &nbsp;·&nbsp;
  <a href="#kurulum">Kurulum</a> &nbsp;·&nbsp;
  <a href="#cümlene-neden-dokunamıyor">Nasıl çalışıyor?</a> &nbsp;·&nbsp;
  <a href="#sırada-ne-var">Sırada ne var?</a> &nbsp;·&nbsp;
  <a href="CONTRIBUTING.md">Katkı</a> &nbsp;·&nbsp;
  <a href="README.md">English</a>
</p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/demo-dark.tr.svg">
  <img src="assets/demo-light.tr.svg" alt="Biri mesaj yazarken Ctrl ve Boşluk tuşlarına basıyor. Küçük bir çubuk dinliyor, ardından cümle mesajda beliriyor." width="100%">
</picture>

> [!NOTE]
> Wordkeep daha çok yeni. Ubuntu 26.04 ve GNOME 50 üzerinde her gün kullanılıyor. Ubuntu ve Debian paketi hazır, test de edildi; ilk sürüm yolda.

## Neden Wordkeep?

Artık çok iyi konuşma modelleri ücretsiz. Ama Linux’ta bunları kullanmak çoğu zaman terminal açıp ayar dosyası kurcalamak demek. Wordkeep hepsini, ilk bakışta anlayacağın tek bir uygulamada topluyor.

- **İlk dakikadan kolay.** Başlatmak da bitirmek de tek kısayol. Mikrofon, kısayol, modeller ve isimler aynı pencerede. Elle düzenlenecek bir dosya yok.
- **Cümlen senin.** “Eee”leri atar, isimleri düzeltir, gerisine karışmaz. Bu bir söz değil: [her kelimeyi kod denetliyor](#cümlene-neden-dokunamıyor).
- **İsimlerini senin ağzından öğrenir.** İsimleri bir kez sesli okursun, onları nasıl söylediğini öğrenir. Yine de yanlış yazarsa kelimeyi seç, doğrusunu yaz; bir daha unutmaz.
- **İki dil, tek kısayol.** İki dil seç, her birine onu en iyi bilen modeli ver, ikinci bir kısayolla aralarında geç. Türkçe konuşurken Türkçe, İngilizce konuşurken İngilizce.
- **Ne yaptığını görürsün.** Dinlerken ekranda küçük bir çubuk durur. Modeller sayfasında neyin çalıştığını ve ekran kartında ne kadar yer tuttuğunu görürsün.
- **Bilgisayarına göre model önerir.** Beğenmezsen tek tıkla değiştir. Bilgisayarın yavaşsa kendi anahtarınla çevrim içi bir hizmet de kullanabilirsin.
- **Söylediğin hiçbir şey kaybolmaz.** Eski diktelerinde ara, kopyala, sil. Ne kadar saklanacağına sen karar ver.
- **Hafif.** Gerçek bir Linux uygulaması. Sen konuşmuyorken o da dinlenir.

<table>
  <tr>
    <td colspan="2"><img src="assets/history.tr.png" alt="Geçmiş sayfası: bugünkü kelime sayısı, sarı kutuda son dikte ve altında öncekiler"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">Söylediğin her şey, bulup kopyalaman için burada</td>
  </tr>
  <tr>
    <td width="50%"><img src="assets/listening.tr.png" alt="Wordkeep dinliyor; süre ve canlı ses çizgisi görünüyor"></td>
    <td width="50%"><img src="assets/names.tr.png" alt="İsimler sayfası, her ismin nasıl yanlış duyulduğuyla birlikte"></td>
  </tr>
  <tr>
    <td align="center">Sen konuşurken</td>
    <td align="center">Tanıdığı isimler</td>
  </tr>
  <tr>
    <td colspan="2"><img src="assets/models.tr.png" alt="Modeller sayfası, bu bilgisayar için önerilen modelle"></td>
  </tr>
  <tr>
    <td colspan="2" align="center">Modeller ve bilgisayarına uygun öneri</td>
  </tr>
</table>

## Cümlene neden dokunamıyor?

Pek çok dikte uygulaması, söylediğini bir dil modeline baştan yazdırır. Wordkeep cümleni modele emanet etmez:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-dark.tr.svg">
  <img src="assets/how-light.tr.svg" alt="Sen söylersin: eee testleri klod kod düzeltsin dedim. Küçük bir model önerir: Testleri Claude Code onarsın dedim. Sonuç: Testleri Claude Code düzeltsin dedim." width="100%">
</picture>

1. [Voxtype](https://github.com/peteonrails/voxtype), sesini bilgisayarındaki bir konuşma modeliyle yazıya döker.
2. Basit kurallar takılmaları atar, öğrettiğin isimleri düzeltir. Ardından küçük bir dil modeli daha derli toplu bir hâlini önerir.
3. Wordkeep ikisini kelime kelime karşılaştırır. Atılan bir “eee”yi, noktalamayı ve senin öğrettiğin isimleri kabul eder. **Geri kalan her değişikliği çöpe atar.**

Model yavaş kalırsa ya da hiç yoksa, söylediğin neyse onu alırsın. Parçaların nasıl bir araya geldiğini [docs/architecture.md](docs/architecture.md) anlatıyor (İngilizce).

## Söylediklerin sende kalır

Sesin, yazdıkların ve isimlerin bilgisayarından çıkmaz. Hesap yok, sunucu yok, takip yok. Wordkeep internete yalnızca güncelleme denetlerken ya da model indirirken bağlanır. Geçmiş, ev klasöründe düz bir dosyadır; istersen kapatırsın.

**Çevrim içi hizmetler senin tercihin.** Bilgisayarın yavaşsa Groq, OpenAI, Mistral, Together AI, Deepgram, ElevenLabs, AssemblyAI, Soniox, xAI ya da kendi sunucunu, kendi anahtarınla kullanabilirsin. O zaman sesin o şirkete gider ve Wordkeep bunu hep “Çevrim içi” yazarak gösterir. Anahtarların bilgisayarında, yalnızca senin okuyabildiğin bir dosyada durur.

## Kurulum

Gerekenler: GNOME 50’li bir Linux, Python 3, GTK 4.16 veya üstü, libadwaita ve bir konuşma modeliyle birlikte kullanıcı servisi olarak çalışan [Voxtype](https://github.com/peteonrails/voxtype#readme) 1.4.3.

Aşağıdakiler elle kurulum adımları. Sıfırdan kurulmuş bir bilgisayarda henüz denenmediler; takıldığın yer olursa [haber ver](../../issues).

**1. Wordkeep’i ve yazı tipini indir**

```sh
git clone https://github.com/yigitcanozdemir/wordkeep.git
cd wordkeep
mkdir -p ~/.local/share/fonts && cp fonts/MonaSans.ttf ~/.local/share/fonts/
```

**2. Uygulamayı aç**

```sh
python3 app/wordkeep.py
```

Kısayolunu ve mikrofonunu Ayarlar’dan seç. Uygulama bilgisayarının diliyle açılır; Ayarlar, Uygulama altından değiştirebilirsin.

**3. Çubuğu ekle, sonra oturumu kapatıp aç**

```sh
cp -r overlay ~/.local/share/gnome-shell/extensions/wordkeep@wordkeep.local
gsettings set org.gnome.shell disable-user-extensions false
```

Yeniden girince Ayarlar’dan “Konuşurken çubuğu göster”i aç.

**4. Toparlamayı ekle (istersen)**

```sh
cp cleanup/cleanup.py ~/.config/voxtype/ && chmod +x ~/.config/voxtype/cleanup.py
touch ~/.config/voxtype/terms.txt
```

Ayarlar’dan “Söylediklerimi toparla”yı aç, sonra Modeller, Toparlama altından bir model seç. İndirip çalıştırmak Wordkeep’in işi. [Ollama](https://ollama.com) kullanıyorsan oradaki modeller de olur.

**Türkçe konuşacaksan** Ayarlar, Diller’den Türkçeyi seç. Wordkeep bilgisayarına en uygun modeli indirir. Modeller sayfasında başka bir model seçebilirsin; orada yalnızca Türkçe bilenler çıkar.

## Sırada ne var?

Önce paket hâlinde, güncellemeleriyle birlikte ilk sürüm. Ardından Türkçe konuşurken araya giren İngilizce kelimeleri daha iyi duymak ve eski bir dikteyi yeniden dinleyebilmek. Tüm liste [yol haritasında](docs/roadmap.md) (İngilizce).

### Nerede çalışıyor?

Hedef, her masaüstünde aynı sade uygulama.

| Sistem | |
|---|---|
| GNOME 50’li Ubuntu 26.04 | Çalışıyor |
| Debian ve GNOME 50 kullanan diğerleri | İlk paketlerle birlikte |
| Fedora ve Arch | Ondan sonra |
| KDE ve Hyprland | Planda. Çubuğu her biri için ayrıca yapmak gerekiyor |
| macOS | Daha sonra |

## Katkı

Fikir, hata bildirimi, kod… Hepsine açığız; Türkçe yazabilirsin. [CONTRIBUTING.md](CONTRIBUTING.md) ile başla, parçaların nasıl birleştiğine [buradan](docs/architecture.md) bak (ikisi de İngilizce).

Uygulamanın Türkçesinde kulağını tırmalayan bir yer varsa `app/words/tr.json` dosyasında düzeltebilirsin.

## Teşekkürler

Wordkeep, Peter Jackson’ın [Voxtype](https://github.com/peteonrails/voxtype) projesinin omuzlarında duruyor: kaydı, konuşma tanımayı ve yapıştırmayı o yapıyor. Yazı tipi, GitHub’ın [Mona Sans](https://github.com/github/mona-sans)’ı.

Wordkeep ayrı bir projedir; Voxtype’ı geliştirenlerin yaptığı ya da desteklediği bir uygulama değildir.

## Lisans

[MIT](LICENSE). Voxtype, Silero VAD, Mona Sans ve [Lobe Icons](https://github.com/lobehub/lobe-icons) kendi lisanslarıyla gelir; hepsi [licenses/](licenses/) klasöründe. Şirket logoları sahiplerine aittir ve yalnızca kimin modelinin kullanıldığını gösterir.
