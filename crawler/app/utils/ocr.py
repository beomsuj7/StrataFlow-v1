"""
OCR (Optical Character Recognition) Service

Extract text from images, charts, infographics from financial news.

Supports:
- Tesseract OCR (local)
- Google Cloud Vision API
- AWS Textract
- Azure Computer Vision
- Image preprocessing for better accuracy

Usage:
    ocr = OCRService(provider="tesseract")
    
    # Extract from image file
    text = await ocr.extract_text("chart.png")
    
    # Extract from URL
    text = await ocr.extract_from_url("https://example.com/image.jpg")
    
    # Extract with preprocessing
    text = await ocr.extract_text(
        "noisy_image.png",
        preprocess=True
    )
"""

import asyncio
from typing import Optional, List, Dict, Any, Literal
from dataclasses import dataclass
from pathlib import Path
import io

try:
    from PIL import Image, ImageEnhance, ImageFilter
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False
    Image = Any

try:
    import pytesseract
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

try:
    from google.cloud import vision as google_vision
    GOOGLE_VISION_AVAILABLE = True
except ImportError:
    GOOGLE_VISION_AVAILABLE = False
    google_vision = None

try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    boto3 = None

try:
    from azure.cognitiveservices.vision.computervision import ComputerVisionClient
    from msrest.authentication import CognitiveServicesCredentials
    AZURE_CV_AVAILABLE = True
except ImportError:
    AZURE_CV_AVAILABLE = False
    ComputerVisionClient = None
    CognitiveServicesCredentials = None

from shared.core.logger import get_logger
import aiohttp
from redis.asyncio import Redis
import hashlib
import json

logger = get_logger(__name__)


@dataclass
class OCRConfig:
    """OCR configuration"""
    provider: Literal["tesseract", "google", "aws", "azure"] = "tesseract"
    language: str = "eng+kor"  # English + Korean
    preprocessing: bool = True
    dpi: int = 300
    cache_ttl: int = 86400  # 24 hours
    tesseract_config: str = "--oem 3 --psm 6"  # LSTM OCR, uniform text block
    # Google Cloud Vision
    google_credentials_path: Optional[str] = None  # GOOGLE_APPLICATION_CREDENTIALS override
    # AWS Textract
    aws_region: str = "us-east-1"
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    # Azure Computer Vision
    azure_endpoint: Optional[str] = None
    azure_subscription_key: Optional[str] = None


@dataclass
class OCRResult:
    """OCR extraction result"""
    text: str
    confidence: Optional[float] = None
    words: Optional[List[Dict[str, Any]]] = None
    metadata: Optional[Dict[str, Any]] = None


class OCRService:
    """
    OCR service for extracting text from images
    """
    
    def __init__(
        self,
        config: Optional[OCRConfig] = None,
        redis: Optional[Redis] = None,
    ):
        self.config = config or OCRConfig()
        self.redis = redis
        
        # Check availability
        if self.config.provider == "tesseract" and not TESSERACT_AVAILABLE:
            logger.warning(
                "Tesseract not installed. Install with: "
                "pip install pytesseract && apt-get install tesseract-ocr"
            )
        
        if not PIL_AVAILABLE:
            logger.warning("Pillow not installed. Install with: pip install Pillow")
    
    async def extract_text(
        self,
        image_path: str,
        preprocess: Optional[bool] = None
    ) -> OCRResult:
        """
        Extract text from image file
        
        Args:
            image_path: Path to image file
            preprocess: Apply preprocessing (default: from config)
        
        Returns:
            OCRResult with extracted text
        """
        if not PIL_AVAILABLE:
            raise ImportError("Pillow is required for image processing")
        
        # Check cache
        if self.redis:
            cache_key = self._get_cache_key(image_path)
            cached = await self.redis.get(cache_key)
            
            if cached:
                logger.debug(f"Cache hit for {image_path}")
                data = json.loads(cached)
                return OCRResult(**data)
        
        # Load image
        image = Image.open(image_path)
        
        # Preprocess if enabled
        if preprocess or (preprocess is None and self.config.preprocessing):
            image = self._preprocess_image(image)
        
        # Extract text based on provider
        if self.config.provider == "tesseract":
            result = await self._extract_tesseract(image)
        elif self.config.provider == "google":
            result = await self._extract_google(image)
        elif self.config.provider == "aws":
            result = await self._extract_aws(image)
        elif self.config.provider == "azure":
            result = await self._extract_azure(image)
        else:
            raise ValueError(f"Unknown OCR provider: {self.config.provider}")
        
        # Cache result
        if self.redis:
            await self.redis.setex(
                cache_key,
                self.config.cache_ttl,
                json.dumps({
                    "text": result.text,
                    "confidence": result.confidence,
                    "metadata": result.metadata
                })
            )
        
        logger.info(f"Extracted {len(result.text)} characters from {image_path}")
        
        return result
    
    async def extract_from_url(
        self,
        url: str,
        preprocess: Optional[bool] = None
    ) -> OCRResult:
        """
        Extract text from image URL
        
        Args:
            url: Image URL
            preprocess: Apply preprocessing
        
        Returns:
            OCRResult with extracted text
        """
        if not PIL_AVAILABLE:
            raise ImportError("Pillow is required")
        
        # Download image
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                image_bytes = await response.read()
        
        # Load image from bytes
        image = Image.open(io.BytesIO(image_bytes))
        
        # Preprocess
        if preprocess or (preprocess is None and self.config.preprocessing):
            image = self._preprocess_image(image)
        
        # Extract text
        if self.config.provider == "tesseract":
            result = await self._extract_tesseract(image)
        elif self.config.provider == "google":
            result = await self._extract_google(image)
        elif self.config.provider == "aws":
            result = await self._extract_aws(image)
        elif self.config.provider == "azure":
            result = await self._extract_azure(image)
        else:
            result = await self._extract_tesseract(image)
        
        logger.info(f"Extracted {len(result.text)} characters from {url}")
        
        return result
    
    def _preprocess_image(self, image: Image.Image) -> Image.Image:
        """
        Preprocess image for better OCR accuracy
        
        Steps:
        1. Convert to grayscale
        2. Increase contrast
        3. Sharpen
        4. Resize to optimal DPI
        5. Apply threshold (binarization)
        
        Args:
            image: Input image
        
        Returns:
            Preprocessed image
        """
        if not PIL_AVAILABLE:
            return image
        
        # Convert to grayscale
        if image.mode != 'L':
            image = image.convert('L')
        
        # Enhance contrast
        enhancer = ImageEnhance.Contrast(image)
        image = enhancer.enhance(2.0)
        
        # Sharpen
        image = image.filter(ImageFilter.SHARPEN)
        
        # Resize to optimal DPI (300)
        width, height = image.size
        scale_factor = self.config.dpi / 72  # Assume input is 72 DPI
        new_width = int(width * scale_factor)
        new_height = int(height * scale_factor)
        image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Apply threshold (binarization)
        # Convert to binary image (black and white)
        threshold = 128
        image = image.point(lambda p: 255 if p > threshold else 0)
        
        return image
    
    async def _extract_tesseract(self, image: Image.Image) -> OCRResult:
        """Extract text using Tesseract OCR"""
        if not TESSERACT_AVAILABLE:
            raise ImportError("pytesseract not installed")
        
        # Run Tesseract
        try:
            # Extract text
            text = pytesseract.image_to_string(
                image,
                lang=self.config.language,
                config=self.config.tesseract_config
            )
            
            # Get confidence data
            data = pytesseract.image_to_data(
                image,
                lang=self.config.language,
                config=self.config.tesseract_config,
                output_type=pytesseract.Output.DICT
            )
            
            # Calculate average confidence
            confidences = [
                float(conf) for conf in data.get('conf', [])
                if conf != '-1'
            ]
            avg_confidence = sum(confidences) / len(confidences) if confidences else None
            
            # Extract words with bounding boxes
            words = []
            for i in range(len(data['text'])):
                if data['text'][i].strip():
                    words.append({
                        'text': data['text'][i],
                        'confidence': float(data['conf'][i]) if data['conf'][i] != '-1' else None,
                        'bbox': {
                            'x': data['left'][i],
                            'y': data['top'][i],
                            'width': data['width'][i],
                            'height': data['height'][i]
                        }
                    })
            
            return OCRResult(
                text=text.strip(),
                confidence=avg_confidence,
                words=words,
                metadata={
                    "provider": "tesseract",
                    "language": self.config.language
                }
            )
        
        except Exception as e:
            logger.error(f"Tesseract OCR failed: {e}")
            return OCRResult(text="", confidence=0.0)
    
    async def _extract_google(self, image: Image.Image) -> OCRResult:
        """
        Extract text using Google Cloud Vision API.

        Requires ``google-cloud-vision`` package and credentials
        (``GOOGLE_APPLICATION_CREDENTIALS`` env var or ``google_credentials_path``).
        """
        if not GOOGLE_VISION_AVAILABLE:
            raise ImportError(
                "google-cloud-vision not installed. "
                "Install with: pip install google-cloud-vision"
            )

        import os
        if self.config.google_credentials_path:
            os.environ.setdefault(
                "GOOGLE_APPLICATION_CREDENTIALS",
                self.config.google_credentials_path,
            )

        try:
            client = google_vision.ImageAnnotatorClient()

            # Convert PIL Image to bytes
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            content = buf.getvalue()

            gv_image = google_vision.Image(content=content)
            response = client.document_text_detection(image=gv_image)

            if response.error.message:
                logger.error("Google Vision error: %s", response.error.message)
                return OCRResult(text="", confidence=0.0)

            annotation = response.full_text_annotation
            text = annotation.text if annotation else ""

            # Aggregate word-level confidence
            words: list[Dict[str, Any]] = []
            confidences: list[float] = []
            if annotation:
                for page in annotation.pages:
                    for block in page.blocks:
                        for paragraph in block.paragraphs:
                            for word in paragraph.words:
                                word_text = "".join(
                                    s.text for s in word.symbols
                                )
                                conf = word.confidence
                                confidences.append(conf)
                                verts = word.bounding_box.vertices
                                words.append({
                                    "text": word_text,
                                    "confidence": conf,
                                    "bbox": {
                                        "x": verts[0].x,
                                        "y": verts[0].y,
                                        "width": verts[2].x - verts[0].x,
                                        "height": verts[2].y - verts[0].y,
                                    },
                                })

            avg_conf = (
                sum(confidences) / len(confidences)
                if confidences
                else None
            )

            return OCRResult(
                text=text.strip(),
                confidence=avg_conf,
                words=words,
                metadata={"provider": "google", "language": self.config.language},
            )
        except Exception as e:
            logger.error("Google Cloud Vision OCR failed: %s", e)
            return OCRResult(text="", confidence=0.0)
    
    async def _extract_aws(self, image: Image.Image) -> OCRResult:
        """
        Extract text using AWS Textract.

        Requires ``boto3`` and valid AWS credentials (env vars, config,
        or explicit ``aws_access_key_id`` / ``aws_secret_access_key``).
        """
        if not BOTO3_AVAILABLE:
            raise ImportError(
                "boto3 not installed. Install with: pip install boto3"
            )

        try:
            kwargs: Dict[str, Any] = {"region_name": self.config.aws_region}
            if self.config.aws_access_key_id and self.config.aws_secret_access_key:
                kwargs["aws_access_key_id"] = self.config.aws_access_key_id
                kwargs["aws_secret_access_key"] = self.config.aws_secret_access_key

            textract = boto3.client("textract", **kwargs)

            # Convert PIL Image to bytes
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            image_bytes = buf.getvalue()

            response = textract.detect_document_text(
                Document={"Bytes": image_bytes}
            )

            lines: list[str] = []
            words: list[Dict[str, Any]] = []
            confidences: list[float] = []

            for block in response.get("Blocks", []):
                if block["BlockType"] == "LINE":
                    lines.append(block.get("Text", ""))
                if block["BlockType"] == "WORD":
                    conf = block.get("Confidence", 0.0)
                    confidences.append(conf)
                    bbox = block.get("Geometry", {}).get("BoundingBox", {})
                    words.append({
                        "text": block.get("Text", ""),
                        "confidence": conf,
                        "bbox": {
                            "x": bbox.get("Left", 0),
                            "y": bbox.get("Top", 0),
                            "width": bbox.get("Width", 0),
                            "height": bbox.get("Height", 0),
                        },
                    })

            text = "\n".join(lines)
            avg_conf = (
                sum(confidences) / len(confidences)
                if confidences
                else None
            )

            return OCRResult(
                text=text.strip(),
                confidence=avg_conf,
                words=words,
                metadata={"provider": "aws", "region": self.config.aws_region},
            )
        except Exception as e:
            logger.error("AWS Textract OCR failed: %s", e)
            return OCRResult(text="", confidence=0.0)
    
    async def _extract_azure(self, image: Image.Image) -> OCRResult:
        """
        Extract text using Azure Computer Vision (Read API).

        Requires ``azure-cognitiveservices-vision-computervision`` + ``msrest``.
        Set ``azure_endpoint`` and ``azure_subscription_key`` in config.
        """
        if not AZURE_CV_AVAILABLE:
            raise ImportError(
                "azure-cognitiveservices-vision-computervision not installed. "
                "Install with: pip install azure-cognitiveservices-vision-computervision msrest"
            )

        if not self.config.azure_endpoint or not self.config.azure_subscription_key:
            raise ValueError(
                "azure_endpoint and azure_subscription_key must be set in OCRConfig"
            )

        try:
            credentials = CognitiveServicesCredentials(
                self.config.azure_subscription_key
            )
            client = ComputerVisionClient(
                self.config.azure_endpoint, credentials
            )

            # Convert PIL Image to bytes stream
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            buf.seek(0)

            # Use the Read API (async operation)
            read_response = client.read_in_stream(buf, raw=True)
            operation_location = read_response.headers["Operation-Location"]
            operation_id = operation_location.split("/")[-1]

            # Poll for result
            import time as _time
            max_retries = 30
            for _ in range(max_retries):
                result = client.get_read_result(operation_id)
                if result.status.lower() in ("succeeded", "failed"):
                    break
                await asyncio.sleep(0.5)

            lines: list[str] = []
            words: list[Dict[str, Any]] = []
            confidences: list[float] = []

            if result.status.lower() == "succeeded":
                for page in result.analyze_result.read_results:
                    for line in page.lines:
                        lines.append(line.text)
                        for word in line.words:
                            conf = word.confidence
                            confidences.append(conf)
                            bb = word.bounding_box  # [x1,y1,x2,y2,x3,y3,x4,y4]
                            words.append({
                                "text": word.text,
                                "confidence": conf,
                                "bbox": {
                                    "x": bb[0] if bb else 0,
                                    "y": bb[1] if bb else 0,
                                    "width": (bb[2] - bb[0]) if bb else 0,
                                    "height": (bb[5] - bb[1]) if bb else 0,
                                },
                            })

            text = "\n".join(lines)
            avg_conf = (
                sum(confidences) / len(confidences)
                if confidences
                else None
            )

            return OCRResult(
                text=text.strip(),
                confidence=avg_conf,
                words=words,
                metadata={
                    "provider": "azure",
                    "endpoint": self.config.azure_endpoint,
                },
            )
        except Exception as e:
            logger.error("Azure Computer Vision OCR failed: %s", e)
            return OCRResult(text="", confidence=0.0)
    
    def _get_cache_key(self, image_path: str) -> str:
        """Generate cache key from image path"""
        # Hash the file path
        hash_obj = hashlib.md5(image_path.encode())
        return f"ocr:{hash_obj.hexdigest()}"
    
    async def extract_numbers(
        self,
        image_path: str
    ) -> List[float]:
        """
        Extract numeric values from image
        
        Useful for charts, tables with financial data
        
        Args:
            image_path: Path to image
        
        Returns:
            List of extracted numbers
        """
        result = await self.extract_text(image_path)
        
        # Extract numbers from text
        import re
        
        # Pattern for numbers (including decimals, commas, percentages)
        pattern = r'[-+]?\d{1,3}(?:,\d{3})*(?:\.\d+)?(?:%)?'
        
        matches = re.findall(pattern, result.text)
        
        # Convert to float (remove commas and %)
        numbers = []
        for match in matches:
            try:
                # Remove commas and percentage
                num_str = match.replace(',', '').replace('%', '')
                numbers.append(float(num_str))
            except ValueError:
                continue
        
        logger.info(f"Extracted {len(numbers)} numbers from {image_path}")
        
        return numbers
    
    async def extract_table(
        self,
        image_path: str
    ) -> List[List[str]]:
        """
        Extract table data from image
        
        Args:
            image_path: Path to table image
        
        Returns:
            2D list representing table (rows x columns)
        """
        result = await self.extract_text(image_path)
        
        # Simple table parsing (split by newlines, then spaces/tabs)
        lines = result.text.split('\n')
        table = []
        
        for line in lines:
            if line.strip():
                # Split by multiple spaces or tabs
                cells = [cell.strip() for cell in line.split('  ') if cell.strip()]
                
                if cells:
                    table.append(cells)
        
        logger.info(f"Extracted {len(table)} rows from table in {image_path}")
        
        return table


# Convenience functions
async def extract_text_quick(image_path: str) -> str:
    """Quick text extraction with default settings"""
    ocr = OCRService()
    result = await ocr.extract_text(image_path)
    return result.text
